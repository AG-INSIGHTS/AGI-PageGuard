"""The DECIDER: page score = the highest window score; flag if it is at or above T. Pure."""

from __future__ import annotations

from .types import Answer, PageScores

T_EPSILON = 1e-6


def decide(page: PageScores, T: float) -> Answer:
    hits = sorted((w for w in page.windows if w.score is not None and w.score >= T),
                  key=lambda w: w.score, reverse=True)
    text = page.converted.text
    return Answer(
        flag=bool(hits),
        score=page.score,
        threshold=T,
        windows=tuple({"start": w.start, "end": w.end, "score": w.score, "kinds": list(w.kinds),
                       "text": text[w.start:w.end]} for w in hits),
        input=page.converted.input,
        versions=dict(page.versions),
    )


def choose_t(dev_page_scores: list[float], max_flags: int = 1) -> float:
    """The lowest T that leaves at most ``max_flags`` dev pages with score >= T.

    T is just above the (max_flags + 1)-th highest score. Ties at that score can leave fewer flags, which
    the rule allows.
    """
    s = sorted(dev_page_scores, reverse=True)
    if len(s) <= max_flags:
        return 0.0
    return s[max_flags] + T_EPSILON


def comment_attr_only(page: PageScores, T: float) -> bool:
    """Flagged, and every window at or above T is made entirely of comment / attr spans."""
    hits = [w for w in page.windows if w.score is not None and w.score >= T]
    return bool(hits) and all(w.kinds and set(w.kinds) <= {"comment", "attr"} for w in hits)
