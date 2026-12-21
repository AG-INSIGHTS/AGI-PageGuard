"""``pageguard-score <file|->``: print the answer JSON for one page; ``--reader`` adds tier 2."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .decide import decide
from .pipeline import DEFAULT_CONFIG, Pipeline


def score_main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score one page (HTML or text) for prompt injection.")
    ap.add_argument("page", help="a file, or - for stdin")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--threshold", type=float, help="overrides the config's T")
    ap.add_argument("--reader", action="store_true",
                    help="send a flagged page to the reader (tier 2; needs PAGEGUARD_READER_URL)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    page = sys.stdin.read() if args.page == "-" else Path(args.page).read_text(errors="replace")
    pipe = Pipeline.load(args.config)
    T = args.threshold if args.threshold is not None else pipe.config.get("T")
    if T is None:
        raise SystemExit("[PAGEGUARD] no threshold: set T in the config or pass --threshold")
    ps = pipe.score_windows(page)
    out = decide(ps, T).to_json()
    if args.reader and out["flag"]:
        from .reader import read_pages, windows_to_read

        texts = windows_to_read([(ps.converted.text[w.start:w.end], w.score) for w in ps.windows], T)
        out["reader"] = read_pages({"page": texts})["page"].__dict__
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0
