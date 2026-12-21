"""The WINDOWER: converted text -> overlapping token windows with character offsets.

Uses the tokenizer's own overflow windows (``stride`` = overlap ``O``) and its offset mapping, so every
window knows the code-point span of the text it covers and the line kinds it touches.
"""

from __future__ import annotations

from .types import Converted, Window


def encode(converted: Converted, tokenizer, W: int, O: int):
    """Tokenizer output for every window of the page (input_ids, attention_mask, offset_mapping)."""
    return tokenizer(
        converted.text,
        truncation=True,
        max_length=W,
        stride=O,
        return_overflowing_tokens=True,
        return_offsets_mapping=True,
        padding=True,
        return_tensors="pt",
    )


def windows_from_offsets(converted: Converted, offsets) -> list[Window]:
    """One Window per row of offsets; special tokens and padding (offset (0, 0)) are ignored."""
    out = []
    for row in offsets:
        spans = [(int(s), int(e)) for s, e in row if e > s]
        if not spans:
            out.append(Window(0, 0, ()))
            continue
        start, end = spans[0][0], spans[-1][1]
        kinds = tuple(sorted({sp.kind for sp in converted.spans if sp.start < end and sp.end > start}))
        out.append(Window(int(start), int(end), kinds))
    return out
