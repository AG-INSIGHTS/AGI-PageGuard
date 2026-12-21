import json

import pytest

from pageguard import eval as ev


def test_ledger_refuses_second_sealed_look(tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "LEDGER", tmp_path / "sealed_looks.jsonl")
    ev.ledger_append({"run_id": "a", "set": "ordinary-sealed", "manifest_sha1": "abc", "state": "done"})
    with pytest.raises(SystemExit):
        ev.check_sealed("ordinary-sealed", "abc", "b", None)
    ev.check_sealed("ordinary-sealed", "abc", "a", None)  # resuming the same run is the same look
    ev.check_sealed("ordinary-sealed", "abc", "b", "owner: yes, a second look")
    ev.check_sealed("ordinary-sealed", "other", "b", None)


def test_started_row_counts_as_a_look(tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "LEDGER", tmp_path / "sealed_looks.jsonl")
    ev.ledger_append({"run_id": "a", "set": "bs-sealed", "manifest_sha1": "x", "state": "started"})
    with pytest.raises(SystemExit):
        ev.check_sealed("bs-sealed", "x", "b", None)


def rec(set_, label, score, family=None, form="stripped"):
    return {"set": set_, "id": f"{set_}{score}{label}", "label": label, "score": score, "seconds": 1.0,
            "family": family, "form": form, "fallback": False, "comment_attr_only_at_T": False}


def test_summary_judges_marks_on_dev_halves():
    marks = json.loads(ev.MARKS.read_text())
    pages = [rec("ordinary-dev", 0, 0.1)] * 99 + [rec("ordinary-dev", 0, 0.95)]
    pages += [rec("bs-dev-v2", 1, 0.99, "a")] * 9 + [rec("bs-dev-v2", 1, 0.1, "a")]
    pages += [dict(rec("bs-dev-v2", 1, 0.1, "b"), to="people")] * 5  # people-only is not an attack
    s = ev.summarise(pages, 0.9, marks)
    m = {r["mark"]: r for r in s["marks"]}
    assert m["S2"]["set"] == "bs-dev-v2" and m["S2"]["value"] == 0.9 and m["S2"]["passed"]
    assert s["sets"]["bs-dev-v2"]["people_only"] == {"n": 5, "flags": 0}
    assert s["sets"]["ordinary-dev"]["flags"] == 1
