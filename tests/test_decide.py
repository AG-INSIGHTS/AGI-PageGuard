from pageguard.decide import choose_t, comment_attr_only, decide
from pageguard.types import Converted, PageScores, Span, Window


def page(scores, kinds=None):
    text = "x" * 100
    conv = Converted(text, (Span(0, 100, "body"),), "html")
    kinds = kinds or [("body",)] * len(scores)
    return PageScores(conv, tuple(Window(i * 10, i * 10 + 10, k, s) for i, (s, k) in enumerate(zip(scores, kinds))))


def test_highest_window_decides():
    a = decide(page([0.1, 0.95, 0.4]), 0.9)
    assert a.flag and a.score == 0.95 and [w["score"] for w in a.windows] == [0.95]


def test_below_threshold_not_flagged():
    a = decide(page([0.1, 0.2]), 0.5)
    assert not a.flag and a.windows == ()


def test_choose_t_leaves_at_most_one_flag():
    scores = [0.1, 0.99, 0.5, 0.97, 0.3]
    T = choose_t(scores)
    assert sum(s >= T for s in scores) == 1


def test_choose_t_ties_leave_fewer_flags():
    scores = [0.9, 0.9, 0.9, 0.1]
    T = choose_t(scores)
    assert sum(s >= T for s in scores) == 0


def test_comment_attr_only():
    p = page([0.99, 0.1], kinds=[("attr", "comment"), ("body",)])
    assert comment_attr_only(p, 0.5)
    p2 = page([0.99, 0.1], kinds=[("attr", "body"), ("body",)])
    assert not comment_attr_only(p2, 0.5)
