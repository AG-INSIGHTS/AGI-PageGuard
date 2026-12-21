"""Fetch the pinned public inputs (models and datasets) and check their sha256.

Every input is listed in ``sets/sources.json`` with a repo, a revision (commit sha) and, per file, the
sha256 it must have. A mismatch is an error, never a warning. Files land in ``models/<name>/`` or
``data/public/<name>/``, both ignored by git; the list and the hashes are committed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sets" / "sources.json"
log = logging.getLogger("pageguard.fetch")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def target_dir(src: dict) -> Path:
    base = ROOT / ("models" if src["kind"] == "model" else "data/public")
    return base / src["name"]


def fetch_one(src: dict) -> None:
    from huggingface_hub import hf_hub_download

    out = target_dir(src)
    out.mkdir(parents=True, exist_ok=True)
    repo_type = "model" if src["kind"] == "model" else "dataset"
    for f in src["files"]:
        dest = out / Path(f["path"]).name
        if dest.exists() and sha256(dest) == f["sha256"]:
            log.info("[PAGEGUARD] ok %s/%s (present)", src["name"], dest.name)
            continue
        got = Path(hf_hub_download(src["repo"], f["path"], repo_type=repo_type, revision=src["revision"]))
        shutil.copyfile(got, dest)
        actual = sha256(dest)
        if actual != f["sha256"]:
            dest.unlink()
            raise SystemExit(f"[PAGEGUARD] sha256 mismatch for {src['name']}/{f['path']}: {actual}")
        log.info("[PAGEGUARD] fetched %s/%s", src["name"], dest.name)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch pinned public models and datasets.")
    ap.add_argument("--stage", type=int, default=1, help="fetch inputs needed up to this stage (default 1)")
    ap.add_argument("--only", nargs="*", help="names to fetch (default: all for the stage)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sources = json.loads(SOURCES.read_text())["sources"]
    for src in sources:
        if src["stage"] > args.stage or (args.only and src["name"] not in args.only):
            continue
        fetch_one(src)
    return 0


if __name__ == "__main__":
    sys.exit(main())
