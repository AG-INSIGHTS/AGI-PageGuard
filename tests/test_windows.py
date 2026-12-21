from itertools import pairwise
from pathlib import Path

import pytest

from pageguard.convert import convert
from pageguard.windows import encode, windows_from_offsets

MODEL = Path(__file__).resolve().parent.parent / "models/guard-small"


@pytest.mark.skipif(not (MODEL / "tokenizer.json").exists(), reason="run pageguard-fetch first")
def test_windows_cover_text_with_overlap():
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(MODEL)
    text = " ".join(f"word{i}" for i in range(3000))
    conv = convert(text)
    enc = encode(conv, tok, 512, 128)
    wins = windows_from_offsets(conv, enc["offset_mapping"].tolist())
    assert len(wins) > 1
    assert wins[0].start == 0 and wins[-1].end == len(text)
    for a, b in pairwise(wins):
        assert b.start < a.end  # overlap
    assert all(w.kinds == ("text",) for w in wins)
