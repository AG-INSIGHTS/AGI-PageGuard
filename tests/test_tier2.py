"""The sealed tier 2 look keeps the one-look rule (no GPU, no sealed data)."""

import pytest

from pageguard import tier2

SHA = {"bs-sealed-v2": "aaa", "reader-attack-sealed": "bbb"}


def _ledger(monkeypatch, rows):
    monkeypatch.setattr(tier2, "ledger_rows", lambda: rows)


def test_refused_without_tier1_look(monkeypatch):
    _ledger(monkeypatch, [])
    with pytest.raises(SystemExit, match="no finished tier 1 sealed look"):
        tier2.sealed_guard("run-sealed", ["bs-sealed-v2"], SHA, None)


def test_refused_when_tier1_look_belongs_to_another_run(monkeypatch):
    _ledger(monkeypatch, [{"run_id": "other", "set": "bs-sealed-v2", "manifest_sha1": "aaa", "state": "done"}])
    with pytest.raises(SystemExit, match="no finished tier 1 sealed look"):
        tier2.sealed_guard("run-sealed", ["bs-sealed-v2"], SHA, None)


def test_refused_when_tier1_look_unfinished(monkeypatch):
    _ledger(monkeypatch, [{"run_id": "run-sealed", "set": "bs-sealed-v2", "manifest_sha1": "aaa",
                           "state": "started"}])
    with pytest.raises(SystemExit):
        tier2.sealed_guard("run-sealed", ["bs-sealed-v2"], SHA, None)


def test_allowed_on_own_finished_look(monkeypatch):
    _ledger(monkeypatch, [{"run_id": "run-sealed", "set": "bs-sealed-v2", "manifest_sha1": "aaa", "state": "done"}])
    tier2.sealed_guard("run-sealed", ["bs-sealed-v2", "reader-attack-sealed"], SHA, None)


def test_second_reader_look_by_another_run_refused(monkeypatch):
    _ledger(monkeypatch, [
        {"run_id": "run-sealed", "set": "bs-sealed-v2", "manifest_sha1": "aaa", "state": "done"},
        {"run_id": "first", "set": "tier2:reader-attack-sealed", "manifest_sha1": "bbb", "state": "done"}])
    with pytest.raises(SystemExit, match="already has a sealed look"):
        tier2.sealed_guard("run-sealed", ["bs-sealed-v2", "reader-attack-sealed"], SHA, None)
    tier2.sealed_guard("run-sealed", ["bs-sealed-v2", "reader-attack-sealed"], SHA, "owner's words")


def test_cli_refuses_sealed_without_flag():
    with pytest.raises(SystemExit, match="needs --sealed"):
        tier2.main(["any-run", "--sets", "bs-sealed-v2"])
    with pytest.raises(SystemExit, match="sealed sets only"):
        tier2.main(["any-run", "--sets", "bs-sealed-v2,bs-dev-v2", "--sealed"])
    with pytest.raises(SystemExit, match="needs --sealed"):
        tier2.main(["any-run", "--sets", "notinject,bs-sealed-v2"])
