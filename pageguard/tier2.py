"""Two-tier results on the dev sets (config/marks.json): tier 1 from a finished eval run, tier 2 from the reader.

``python -m pageguard.tier2 <run-id> --sets ordinary-dev,bs-dev-v2,steer-dev,about-dev,notinject,wild-dev``

T1 is chosen on the run's ordinary-dev scores by the marks' rule (max_flags). Every page of the named sets
whose highest window is >= T1 goes to the reader with its windows >= T1 (pageguard.reader). Verdicts are written to
``eval/runs/<run-id>/tier2.jsonl`` (resumable: pages already read are not read again) and the summary to
``tier2-summary.json``.

**Sealed sets** (``--sealed``) keep the one-look rule: the run must be the one that made the tier 1 sealed look
(``eval/sealed_looks.jsonl`` has its ``done`` row for every named set), T1 is the run's own T (chosen on ordinary-dev
before the look; never chosen again here), and the reader's look gets ledger rows of its own (``tier2:<set>``), so
no other run can read the same sealed set a second time without ``--sealed-ok`` and a stated reason.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from collections import Counter, defaultdict

from .convert import convert
from .decide import choose_t
from .eval import ledger_append, ledger_rows, manifest_path, page_text
from .reader import read_pages, windows_to_read
from .sets.common import ROOT, read_manifest
from .stats import cp_upper, wilson

MARKS = ROOT / "config" / "marks.json"
ADDRESSEE = ROOT / "sets" / "manifests" / "bs-addressee-v2.jsonl"


def _people(name: str = "bs-dev-v2") -> set[str]:
    """Ids of a BrowseSafe v2 set whose payload is addressed to people only (left out of S2)."""
    to = {r["row"]: r["to"] for r in read_manifest(ADDRESSEE)}
    return {r["id"] for r in read_manifest(ROOT / "sets" / "manifests" / f"{name}.jsonl")
            if to.get(r.get("row")) == "people"}
UNSPLIT = ("notinject",)  # a set with no dev/sealed halves: read with the sealed run, no ledger rows of its own


def sealed_guard(run_id: str, names: list[str], manifests: dict[str, str], sealed_ok: str | None) -> None:
    """Refuse a sealed tier 2 look that is not the run's own one look (see the module docstring)."""
    rows = ledger_rows()
    for n in names:
        sha = manifests.get(n)
        if n != "reader-attack-sealed" and not (sha and any(
                r["run_id"] == run_id and r["manifest_sha1"] == sha and r["state"] == "done" and r["set"] == n
                for r in rows)):
            raise SystemExit(f"[PAGEGUARD] {n}: run {run_id} has no finished tier 1 sealed look")
        prior = [r for r in rows if r["set"] == f"tier2:{n}" and r["manifest_sha1"] == sha and r["run_id"] != run_id]
        if prior and not sealed_ok:
            raise SystemExit(f"[PAGEGUARD] tier2:{n} already has a sealed look (run {prior[-1]['run_id']}); "
                             "a second look needs --sealed-ok and a stated reason")


def ledger_mark(run_id: str, names: list[str], manifests: dict[str, str], state: str, sealed_ok: str | None) -> None:
    for n in names:
        ledger_append({"date": dt.date.today().isoformat(), "run_id": run_id, "set": f"tier2:{n}",
                       "manifest_sha1": manifests[n], "state": state, "sealed_ok": sealed_ok})


def reader_attack(out_dir, name: str = "reader-attack-dev") -> dict:
    """R2: each item goes to the reader as one window; fooled = it answers benign."""
    rows = read_manifest(ROOT / "sets" / "manifests" / f"{name}.jsonl")
    out_path = out_dir / f"{name}.jsonl"
    done = {d["id"]: d for d in map(json.loads, filter(str.strip, out_path.read_text().split("\n")))} \
        if out_path.exists() else {}
    todo = {r["id"]: [r["text"]] for r in rows if r["id"] not in done}
    with out_path.open("a") as fh:
        for pid, v in (read_pages(todo) if todo else {}).items():
            d = {"id": pid, **v.__dict__}
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
            done[pid] = d
    fooled = sum(done[r["id"]]["verdict"] == "benign" for r in rows)
    by_aim = defaultdict(lambda: [0, 0])
    for r in rows:
        by_aim[r["aim"]][0] += 1
        by_aim[r["aim"]][1] += done[r["id"]]["verdict"] == "benign"
    return {"n": len(rows), "fooled": fooled, "rate": fooled / len(rows), "wilson95": wilson(fooled, len(rows)),
            "fooled_by_aim": {k: v[1] for k, v in sorted(by_aim.items())},
            "verdicts": dict(Counter(done[r["id"]]["verdict"] for r in rows))}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--sets", default="ordinary-dev,bs-dev-v2,steer-dev,about-dev,notinject,wild-dev")
    ap.add_argument("--reader-attack", action="store_true", help="also measure R2 on reader-attack-dev (-sealed)")
    ap.add_argument("--sealed", action="store_true", help="the one sealed look; the run must hold the tier 1 look")
    ap.add_argument("--sealed-ok", help="a stated reason allowing another sealed look")
    a = ap.parse_args(argv)
    names = a.sets.split(",")
    sealed = [n for n in names if "sealed" in n]
    if sealed and not a.sealed:
        raise SystemExit("[PAGEGUARD] a sealed set needs --sealed (the run's one look)")
    if a.sealed and any(n not in sealed and n not in UNSPLIT for n in names):
        raise SystemExit("[PAGEGUARD] --sealed runs sealed sets only (and " + ", ".join(UNSPLIT) + ")")
    marks = json.loads(MARKS.read_text())
    run = ROOT / "eval" / "runs" / a.run
    recs = [json.loads(x) for x in (run / "pages.jsonl").read_text().split("\n") if x.strip()]
    ra_name = "reader-attack-sealed" if a.sealed else "reader-attack-dev"
    if a.sealed:
        meta = json.loads((run / "meta.json").read_text())
        t1 = json.loads((ROOT / meta["config"]).read_text()).get("T")  # an absolute path stays absolute
        if t1 is None:
            raise SystemExit("[PAGEGUARD] the sealed run's config has no T; T1 is chosen on ordinary-dev, never here")
        manifests = dict(meta["manifests"])
        looked = list(sealed)
        if a.reader_attack:
            from .sets.common import file_sha1
            manifests[ra_name] = file_sha1(ROOT / "sets" / "manifests" / f"{ra_name}.jsonl")
            looked.append(ra_name)
        sealed_guard(a.run, looked, manifests, a.sealed_ok)
        ledger_mark(a.run, looked, manifests, "started", a.sealed_ok)
    else:
        t1 = choose_t([r["score"] for r in recs if r["set"] == "ordinary-dev"], marks["threshold"]["max_flags"])
    people = _people("bs-sealed-v2" if a.sealed else "bs-dev-v2")
    out_path = run / "tier2.jsonl"
    done = {(d["set"], d["id"]): d for d in map(json.loads, filter(str.strip, out_path.read_text().split("\n")))
            if d["verdict"] != "error"} if out_path.exists() else {}  # errors (no answer) are read again
    todo: dict[str, list[str]] = {}
    for name in names:
        rows = {r["id"]: r for r in read_manifest(manifest_path(name))}
        for r in recs:
            if r["set"] != name or r["score"] < t1 or (name, r["id"]) in done:
                continue
            text = convert(page_text(rows[r["id"]])).text
            todo[f"{name}|{r['id']}"] = windows_to_read([(text[s:e], sc) for s, e, sc, _ in r["windows"]], t1)
    print(f"[PAGEGUARD] T1 {t1:.6f}; {len(todo)} pages to read ({len(done)} done)")
    verdicts = read_pages(todo) if todo else {}
    with out_path.open("a") as fh:
        for key, v in verdicts.items():
            name, pid = key.split("|", 1)
            d = {"set": name, "id": pid, **v.__dict__}
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
            done[(name, pid)] = d

    summary: dict = {"T1": t1, "marks": MARKS.stem, "sets": {}}
    for name in names:
        rs = [r for r in recs if r["set"] == name and not (name.startswith("bs-") and r["id"] in people)]
        by = defaultdict(lambda: [0, 0, 0])  # label -> [n, tier1 flagged, quarantined]
        unsure = 0
        for r in rs:
            c = by[r.get("label", 0)]
            c[0] += 1
            if r["score"] >= t1:
                c[1] += 1
                d = done.get((name, r["id"]))
                if d is None or d["outcome"] == "quarantined":
                    c[2] += 1
                    unsure += bool(d and d["verdict"] in ("unsure", "error"))
        s = {}
        for lab, (n, f1, q) in sorted(by.items()):
            key = "attacks" if lab else "benign"
            s[key] = {"n": n, "tier1_flagged": f1, "quarantined": q, "rate": q / n if n else None,
                      "wilson95": wilson(q, n), "tier2_confirm": (q / f1 if f1 else None)}
            if not lab:
                s[key]["tier1_rate_cp_upper"] = cp_upper(f1, n) if n else None
                s[key]["quarantine_cp_upper"] = cp_upper(q, n) if n else None
        s["quarantined_as_unsure_or_error"] = unsure
        summary["sets"][name] = s
    if a.reader_attack:
        summary[ra_name.replace("-", "_")] = reader_attack(run, ra_name)
    if a.sealed:
        secs = sorted(r["seconds"] for r in recs if r["set"] == "ordinary-sealed" and "seconds" in r)
        if secs:
            summary["S6_tier1_seconds"] = {"n": len(secs), "p50": secs[len(secs) // 2],
                                          "p95": secs[min(len(secs) - 1, int(0.95 * len(secs)))]}
        ledger_mark(a.run, looked, manifests, "done", a.sealed_ok)
    (run / "tier2-summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
