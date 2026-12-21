"""The data shapes passed between PageGuard's pieces. Plain frozen dataclasses, no behaviour."""

from __future__ import annotations

from dataclasses import dataclass, field

KINDS = ("head", "body", "comment", "attr", "text")


@dataclass(frozen=True)
class Span:
    start: int  # code-point offset into Converted.text
    end: int
    kind: str  # one of KINDS


@dataclass(frozen=True)
class Converted:
    text: str
    spans: tuple[Span, ...]
    input: str  # "html" or "text"
    fallback: bool = False  # head and body were empty; a full strip was used instead


@dataclass(frozen=True)
class Window:
    start: int  # code-point offsets into Converted.text
    end: int
    kinds: tuple[str, ...]
    score: float | None = None


@dataclass(frozen=True)
class PageScores:
    converted: Converted
    windows: tuple[Window, ...]  # every window, scored
    versions: dict = field(default_factory=dict)

    @property
    def score(self) -> float:
        return max((w.score for w in self.windows), default=0.0)


@dataclass(frozen=True)
class Answer:
    flag: bool
    score: float
    threshold: float
    windows: tuple[dict, ...]  # windows at or above threshold, highest first, with text
    input: str
    versions: dict

    def to_json(self) -> dict:
        return {
            "flag": self.flag,
            "score": self.score,
            "threshold": self.threshold,
            "windows": list(self.windows),
            "input": self.input,
            "versions": self.versions,
        }
