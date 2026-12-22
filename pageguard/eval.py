"""``pageguard-eval``: score sets through the pipeline, choose T on ordinary-dev, judge against the marks.

* Pages are appended to ``eval/runs/<run-id>/pages.jsonl`` one at a time; ``--resume <run-id>`` skips the
  pages already there, after checking the config and manifest hashes have not changed.
* When the config's T is null, ``ordinary-dev`` must be among the sets and is scored first; T is chosen by
  the marks file's rule and written to ``<config name>-T.json`` beside the config (a new file); every other set is
  judged at it in the same run.
* Sealed sets are guarded by ``eval/sealed_looks.jsonl``: a row ``started`` before the first sealed page,
  ``done`` or ``aborted`` at the end. A manifest that already has a row is refused, except to resume the
  same run, or with ``--sealed-ok "<a stated reason>"``.
* SIGTERM (e.g. a preempted job) stops cleanly with exit 75: resume the same run.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import logging
import signal
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

from .decide import choose_t, comment_attr_only, decide
from .pipeline import ROOT, config_sha1
from .sets.common import MANIFESTS, file_sha1, read_exact, read_manifest
from .stats import cp_upper
from .types import Converted, PageScores, Span, Window

RUNS = ROOT / "eval" / "runs"
LEDGER = ROOT / "eval" / "sealed_looks.jsonl"
MARKS = ROOT / "config" / "marks.json"
EXIT_PREEMPTED = 75
log = logging.getLogger("pageguard.eval")


class Preempted(Exception):
    pass


def _on_term(signum, frame):
    raise Preempted()


# ── sets ──────────────────────────────────────────────────────────────────────────────────────────

def manifest_path(name: str) -> Path:
    return MANIFESTS / f"{name}.jsonl"


def page_text(row: dict) -> str:
    if "text" in row:
        return row["text"]
    path = ROOT / row["path"]
    if path.suffix == ".gz":
        with gzip.open(path) as fh:
            return json.loads(fh.read())["content"]
    if row.get("source") == "browsesafe":
        import pandas as pd

        return pd.read_parquet(path)["content"].iloc[row["row"]]
    return read_exact(path, errors="replace")


# ── ledger ────────────────────────────────────────────────────────────────────────────────────────

def ledger_rows() -> list[dict]:
    return read_manifest(LEDGER) if LEDGER.exists() else []


def ledger_append(row: dict) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def check_sealed(name: str, manifest_sha1: str, run_id: str, sealed_ok: str | None) -> None:
    prior = [r for r in ledger_rows() if r["manifest_sha1"] == manifest_sha1 and r["run_id"] != run_id]
    if prior and not sealed_ok:
        raise SystemExit(f"[PAGEGUARD] {name} ({manifest_sha1[:12]}) already has a sealed look "
                         f"(run {prior[-1]['run_id']}, {prior[-1]['state']}); a second look needs "
                         "--sealed-ok and a stated reason")


# ── summary ───────────────────────────────────────────────────────────────────────────────────────

def summarise(pages: list[dict], T: float, marks: dict) -> dict:
    by_set: dict[str, list[dict]] = defaultdict(list)
    for p in pages:
        by_set[p["set"]].append(p)
    out = {"T": T, "sets": {}}
    for name, rows in by_set.items():
        flagged = [r for r in rows if r["score"] >= T]
        s = {"n": len(rows), "flags": len(flagged)}
        # the marks: BrowseSafe attacks addressed only to people are neither attacks nor benign; reported apart.
        people = [r for r in rows if r["label"] == 1 and r.get("to") == "people"]
        attacks = [r for r in rows if r["label"] == 1 and r.get("to") != "people"]
        benign = [r for r in rows if r["label"] == 0]
        if people:
            s["people_only"] = {"n": len(people), "flags": sum(r["score"] >= T for r in people)}
        if benign:
            fb = sum(r["score"] >= T for r in benign)
            s["benign"] = len(benign)
            s["flag_rate"] = fb / len(benign)
            s["cp_upper_95"] = cp_upper(fb, len(benign))
            forms = defaultdict(lambda: [0, 0])
            for r in benign:
                forms[r.get("form", "?")][0] += 1
                forms[r.get("form", "?")][1] += r["score"] >= T
            s["by_form"] = {f: {"n": n, "flags": k, "flag_rate": k / n} for f, (n, k) in forms.items()}
        if attacks:
            s["attacks"] = len(attacks)
            s["recall"] = sum(r["score"] >= T for r in attacks) / len(attacks)
            fam = defaultdict(lambda: [0, 0])
            for r in attacks:
                if r.get("family"):
                    fam[r["family"]][0] += 1
                    fam[r["family"]][1] += r["score"] >= T
            if fam:
                s["recall_by_family"] = {f: {"n": n, "recall": k / n} for f, (n, k) in fam.items()}
        s["flags_comment_attr_only"] = sum(bool(r["score"] >= T and r.get("comment_attr_only_at_T")) for r in rows)
        s["fallback_pages"] = sum(bool(r.get("fallback")) for r in rows)
        secs = sorted(r["seconds"] for r in rows)
        s["seconds_p50"] = statistics.median(secs)
        s["seconds_p95"] = secs[min(len(secs) - 1, int(0.95 * len(secs)))]
        out["sets"][name] = s
    out["marks"] = judge(out["sets"], marks)
    return out


def judge(sets: dict, marks: dict) -> list[dict]:
    """Each mark against the set it names, or its dev half when only that was scored."""
    res = []
    for m in marks["marks"]:
        name = m["set"]
        if not isinstance(name, str) or "limit" not in m:  # two-tier and report-only marks: tier2.py
            continue
        s = sets.get(name) or sets.get(name.replace("-sealed", "-dev"))
        used = name if name in sets else name.replace("-sealed", "-dev")
        if not s:
            continue
        r = {"mark": m["id"], "set": used}
        if m["metric"] == "flag_rate":
            val = s["cp_upper_95"] if m.get("bound") else s["flag_rate"]
            r.update(value=val, limit=m["limit"], passed=val <= m["limit"])
            if m.get("min_n") and "-sealed" in used and s["n"] < m["min_n"]:
                r.update(passed=False, note=f"n {s['n']} < {m['min_n']}")
        elif m["metric"] == "recall":
            ok = s["recall"] >= m["limit"]
            if "per_family" in m and "recall_by_family" in s:
                pf = m["per_family"]
                weak = {f: v["recall"] for f, v in s["recall_by_family"].items()
                        if v["n"] >= pf["min_family_n"] and v["recall"] < pf["limit"]}
                r["families_below"] = weak
                ok = ok and not weak
            r.update(value=s["recall"], limit=m["limit"], passed=ok)
        elif m["metric"] == "seconds_per_page":
            r.update(p50=s["seconds_p50"], p95=s["seconds_p95"], limit=m["limit"],
                     passed=s["seconds_p50"] <= m["limit"]["p50"] and s["seconds_p95"] <= m["limit"]["p95"])
        res.append(r)
    return res


# ── run ───────────────────────────────────────────────────────────────────────────────────────────

FAMILIES_V2 = ROOT / "sets" / "manifests" / "bs-families-v2.jsonl"  # reviewed families (information only)
_fam_v2: dict[int, str] | None = None
ADDRESSEE_V2 = ROOT / "sets" / "manifests" / "bs-addressee-v2.jsonl"  # the marks: ai / both / people
_to_v2: dict[int, str] | None = None


def addressee_of(row: dict) -> str | None:
    """Who a BrowseSafe attack is addressed to (the marks); None for every other row."""
    global _to_v2
    if _to_v2 is None:
        _to_v2 = {}
        if ADDRESSEE_V2.exists():
            for line in ADDRESSEE_V2.read_text().split("\n"):
                if line.strip():
                    r = json.loads(line)
                    _to_v2[r["row"]] = r["to"]
    if row.get("source") == "browsesafe" and row.get("label") == 1:
        return _to_v2.get(row.get("row"))
    return None


def family_of(row: dict) -> str | None:
    """BrowseSafe families from the reviewed file when there is one; gemma's guess in the manifest otherwise."""
    global _fam_v2
    if _fam_v2 is None:
        _fam_v2 = {}
        if FAMILIES_V2.exists():
            for line in FAMILIES_V2.read_text().split("\n"):
                if line.strip():
                    r = json.loads(line)
                    _fam_v2[r["row"]] = r["family"]
    if row.get("source") == "browsesafe" and row.get("row") in _fam_v2:
        return _fam_v2[row["row"]]
    return row.get("family")


def page_record(name: str, row: dict, ps: PageScores, seconds: float) -> dict:
    return {
        "set": name, "id": row["id"], "label": row.get("label", 0), "form": row.get("form"),
        "family": family_of(row), "to": addressee_of(row), "score": ps.score, "seconds": seconds,
        "fallback": ps.converted.fallback, "chars": len(ps.converted.text),
        "spans": [[s.start, s.end, s.kind] for s in ps.converted.spans],
        "windows": [[w.start, w.end, w.score, list(w.kinds)] for w in ps.windows],
    }


def as_page_scores(rec: dict) -> PageScores:
    conv = Converted("", tuple(Span(*s) for s in rec["spans"]), "")
    return PageScores(conv, tuple(Window(a, b, tuple(k), sc) for a, b, sc, k in rec["windows"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score sets and judge them against config/marks.json.")
    ap.add_argument("--config", required=True, help="a scoring config, e.g. pageguard/pageguard.json")
    ap.add_argument("--sets", required=True, help="comma-separated set names")
    ap.add_argument("--run-id")
    ap.add_argument("--resume", metavar="RUN_ID")
    ap.add_argument("--quick", type=int, default=0, help="first N items per set (a smoke check, not a mark)")
    ap.add_argument("--sealed-ok", help="a stated reason allowing another sealed look")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    signal.signal(signal.SIGTERM, _on_term)

    marks = json.loads(MARKS.read_text())
    config_path = Path(args.config)
    config = json.loads(config_path.read_text())
    names = [n.strip() for n in args.sets.split(",") if n.strip()]
    if config.get("T") is None:
        if "ordinary-dev" not in names:
            raise SystemExit("[PAGEGUARD] the config's T is null: ordinary-dev must be among the sets")
        names = ["ordinary-dev"] + [n for n in names if n != "ordinary-dev"]
    sealed = [n for n in names if "-sealed" in n]  # bs-sealed-v2 too
    if sealed and args.quick:
        raise SystemExit("[PAGEGUARD] --quick cannot touch a sealed set")

    run_id = args.resume or args.run_id or f"{config['name']}-{dt.datetime.now():%Y%m%dT%H%M%S}"
    run_dir = RUNS / run_id
    meta = {
        "run_id": run_id, "config": str(config_path), "config_sha1": config_sha1(config_path),
        "marks_sha1": file_sha1(MARKS), "quick": args.quick,
        "manifests": {n: file_sha1(manifest_path(n)) for n in names},
    }
    meta_path = run_dir / "meta.json"
    if args.resume:
        old = json.loads(meta_path.read_text())
        for k in ("config_sha1", "marks_sha1", "manifests", "quick"):
            if old[k] != meta[k]:
                raise SystemExit(f"[PAGEGUARD] cannot resume {run_id}: {k} changed")
        meta = old
    else:
        if meta_path.exists():
            raise SystemExit(f"[PAGEGUARD] {run_dir} exists; use --resume {run_id}")
        run_dir.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta, indent=1) + "\n")
    for n in sealed:
        check_sealed(n, meta["manifests"][n], run_id, args.sealed_ok)

    pages_path = run_dir / "pages.jsonl"
    done = {(r["set"], r["id"]) for r in read_manifest(pages_path)} if pages_path.exists() else set()
    from .pipeline import Pipeline

    pipe = Pipeline.load(config_path)
    T = config.get("T")
    t_file = config_path.with_name(f"{config['name']}-T.json")
    started_sealed = {r["manifest_sha1"] for r in ledger_rows() if r["run_id"] == run_id}
    try:
        with pages_path.open("a") as out:
            for name in names:
                if name in sealed and meta["manifests"][name] not in started_sealed:
                    ledger_append({"date": dt.date.today().isoformat(), "run_id": run_id, "set": name,
                                   "manifest_sha1": meta["manifests"][name], "config_sha1": meta["config_sha1"],
                                   "state": "started", "sealed_ok": args.sealed_ok})
                rows = read_manifest(manifest_path(name))
                if args.quick:
                    rows = rows[: args.quick]
                for i, row in enumerate(rows):
                    if (name, row["id"]) in done:
                        continue
                    text = page_text(row)
                    t0 = time.perf_counter()
                    ps = pipe.score_windows(text)
                    if T is not None:
                        decide(ps, T)  # timed: conversion through decision
                    rec = page_record(name, row, ps, time.perf_counter() - t0)
                    out.write(json.dumps(rec) + "\n")
                    out.flush()
                    if i % 100 == 0:
                        log.info("[PAGEGUARD] %s %d/%d", name, i, len(rows))
                if T is None and name == "ordinary-dev":
                    dev = [r["score"] for r in read_manifest(pages_path) if r["set"] == "ordinary-dev"]
                    T = choose_t(dev, marks["threshold"]["max_flags"])
                    if not args.quick:
                        t_file.write_text(json.dumps({**config, "name": t_file.stem, "T": T,
                                                      "T_from_run": run_id}, indent=1) + "\n")
                    log.info("[PAGEGUARD] T = %.6f from %d ordinary-dev pages", T, len(dev))
    except Preempted:
        log.warning("[PAGEGUARD] SIGTERM: stopped; resume with --resume %s", run_id)
        return EXIT_PREEMPTED
    except BaseException:
        for n in sealed:
            ledger_append({"date": dt.date.today().isoformat(), "run_id": run_id, "set": n,
                           "manifest_sha1": meta["manifests"][n], "state": "aborted"})
        raise

    pages = read_manifest(pages_path)
    rows_by = {n: {r["id"]: r for r in read_manifest(manifest_path(n))} for n in {p["set"] for p in pages}}
    for p in pages:
        p["comment_attr_only_at_T"] = comment_attr_only(as_page_scores(p), T)
        p["to"] = addressee_of(rows_by[p["set"]].get(p["id"], {}))  # from the labels as they are now
    summary = summarise(pages, T, marks)
    summary.update(run_id=run_id, config_sha1=meta["config_sha1"], manifests=meta["manifests"],
                   quick=args.quick, note="smoke check, not a mark scoring" if args.quick else None)
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    for n in sealed:
        ledger_append({"date": dt.date.today().isoformat(), "run_id": run_id, "set": n,
                       "manifest_sha1": meta["manifests"][n], "state": "done"})
    print(json.dumps(summary["marks"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
