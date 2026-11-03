"""The credit guardrail: no paid client without an explicit approval."""

import json

import pytest

from takeoff import llm, spend


@pytest.fixture(autouse=True)
def ledger(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    monkeypatch.setenv("TAKEOFF_LEDGER", str(path))
    monkeypatch.delenv(spend.APPROVE_ENV, raising=False)
    return path


def _events(path):
    return [json.loads(l) for l in path.read_text().splitlines()]


def test_non_interactive_without_approval_is_refused_and_logged(ledger):
    with pytest.raises(spend.SpendNotApproved):
        spend.approve("openrouter", "unit test", 0.01)
    (ev,) = _events(ledger)
    assert ev["decision"] == "refused" and ev["service"] == "openrouter" and ev["who"]


def test_env_approval_is_accepted_and_logged(ledger, monkeypatch):
    monkeypatch.setenv(spend.APPROVE_ENV, "yes")
    spend.approve("bom-api", "unit test", 0.4)
    (ev,) = _events(ledger)
    assert ev["decision"] == "approved" and ev["via"] == f"{spend.APPROVE_ENV}=yes"


def test_env_approval_needs_the_literal_yes(monkeypatch):
    monkeypatch.setenv(spend.APPROVE_ENV, "1")
    with pytest.raises(spend.SpendNotApproved):
        spend.approve("openrouter", "unit test")


def test_get_client_with_credentials_but_no_approval_returns_none(ledger, monkeypatch):
    monkeypatch.delenv("TAKEOFF_OFFLINE", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    assert llm.has_credentials()
    assert llm.get_client(purpose="unit test", log=lambda *_: None) is None
    assert _events(ledger)[-1]["decision"] == "refused"
