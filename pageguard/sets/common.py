"""Shared helpers for the test sets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MANIFESTS = ROOT / "sets" / "manifests"
PUBLIC = ROOT / "data" / "public"
SEED = 1217


def sha1(s: str | bytes) -> str:
    return hashlib.sha1(s.encode("utf-8", "surrogatepass") if isinstance(s, str) else s).hexdigest()


def file_sha1(p: Path) -> str:
    return hashlib.sha1(Path(p).read_bytes()).hexdigest()


def write_manifest(path: Path, rows: list[dict], overwrite: bool = False) -> str:
    """Write JSON lines once. Refuses to overwrite: a manifest is never edited."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise SystemExit(f"[PAGEGUARD] {path} exists; manifests are never edited (write a new name)")
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return file_sha1(path)


def read_manifest(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().split("\n") if line.strip()]


def read_exact(path: Path, errors: str = "strict") -> str:
    """A text file exactly as written (no newline translation: \\r\\n stays \\r\\n)."""
    with open(path, encoding="utf-8", errors=errors, newline="") as fh:
        return fh.read()
