import json
from decimal import Decimal

import pytest

from agentx.openrouter import Ledger, OpenRouter, ResearchError, amount

SECRET = "sk-or-fake-test-only-secret"
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}


def setup_client(tmp_path, transport, **kwargs):
    env = tmp_path / ".env"
    env.write_text("AGENTX_LLM_API_KEY=" + SECRET + "\nAGENTX_LLM_MAX_BUDGET_USD=10\n", encoding="utf-8")
    return OpenRouter(env_path=env, directory=tmp_path / "outputs", ledger_path=tmp_path / "ledger.sqlite", transport=transport, **kwargs)


def response(cost=.0001, content='{"ok":true}', finish="stop"):
    return {"usage": {"cost": cost, "prompt_tokens": 20, "completion_tokens": 4},
            "choices": [{"finish_reason": finish, "message": {"content": content}}]}


def test_real_response_accounted_and_authorization_not_logged(tmp_path):
    captured = []
    def transport(route, payload):
        captured.append(payload)
        return response()
    client = setup_client(tmp_path, transport)
    proposed, _, _ = client.chat([{"role": "user", "content": "hello"}], SCHEMA, tag="probe", max_tokens=128)
    assert proposed == {"ok": True}
    assert client.ledger.totals()["spent"] == Decimal("0.0001")
    assert SECRET not in client.trace.read_text()
    assert SECRET not in json.dumps(captured)
    assert captured[0]["provider"]["require_parameters"] is True
    assert captured[0]["provider"]["max_price"] == {"prompt": .5, "completion": 2.}


def test_raw_provider_echo_cannot_leak_key_to_trace(tmp_path):
    output = response()
    output["debug"] = SECRET
    client = setup_client(tmp_path, lambda *_: output)
    client.chat([], SCHEMA, tag="probe")
    assert SECRET not in client.trace.read_text()
    assert "[REDACTED]" in client.trace.read_text()


def test_budget_exhaustion_sends_no_request(tmp_path):
    def forbidden(*_):
        pytest.fail("No network call may happen when reservation exceeds budget")
    client = setup_client(tmp_path, forbidden, budget=".000001")
    with pytest.raises(ResearchError, match="budget exhausted"):
        client.chat([], SCHEMA, tag="probe")
    assert client.ledger.totals()["calls"] == 0


def test_timeout_reservation_blocks_restart_without_retry(tmp_path):
    calls = []
    def timeout(*_):
        calls.append(1)
        raise ResearchError("timed out")
    client = setup_client(tmp_path, timeout)
    with pytest.raises(ResearchError):
        client.chat([], SCHEMA, tag="probe")
    restarted = setup_client(tmp_path, timeout)
    with pytest.raises(ResearchError, match="uncertain billing"):
        restarted.chat([], SCHEMA, tag="probe")
    assert len(calls) == 1
    assert restarted.ledger.totals()["pending"] == 1


def test_missing_cost_is_not_treated_as_free(tmp_path):
    output = response()
    del output["usage"]["cost"]
    client = setup_client(tmp_path, lambda *_: output)
    with pytest.raises(ResearchError, match="omitted usage.cost"):
        client.chat([], SCHEMA, tag="probe")
    assert client.ledger.totals()["pending"] == 1


@pytest.mark.parametrize("content,finish", [('not json', 'stop'), ('{}', 'length'), (None, 'stop')])
def test_invalid_or_truncated_model_output_still_accounts_cost(tmp_path, content, finish):
    client = setup_client(tmp_path, lambda *_: response(content=content, finish=finish))
    with pytest.raises(ResearchError):
        client.chat([], SCHEMA, tag="probe")
    assert client.ledger.totals()["spent"] == Decimal(".0001")
    assert client.ledger.totals()["pending"] == 0
    assert json.loads(client.trace.read_text())["status"] == "failed"


def test_unexpected_charge_persistently_blocks_further_calls(tmp_path):
    ledger = Ledger(tmp_path / "spend.sqlite", 1)
    ident = ledger.reserve(".001")
    with pytest.raises(ResearchError, match="exceeded"):
        ledger.settle(ident, ".01")
    restarted = Ledger(tmp_path / "spend.sqlite", 1)
    with pytest.raises(ResearchError, match="Accounting anomaly"):
        restarted.reserve(".001")


def test_two_clients_share_pending_reservation_and_cap(tmp_path):
    one = Ledger(tmp_path / "spend.sqlite", 1)
    two = Ledger(tmp_path / "spend.sqlite", 1)
    ident = one.reserve(".8")
    with pytest.raises(ResearchError, match="uncertain billing"):
        two.reserve(".3")
    one.settle(ident, ".8")
    with pytest.raises(ResearchError, match="budget exhausted"):
        two.reserve(".3")


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-1", "not-a-number"])
def test_invalid_accounting_values_rejected(value):
    with pytest.raises(ResearchError):
        amount(value)


def test_unapproved_endpoint_never_receives_credentials(tmp_path):
    env = tmp_path / ".env"
    env.write_text("AGENTX_LLM_API_KEY=" + SECRET + "\nAGENTX_LLM_BASE_URL=https://example.com\n")
    with pytest.raises(ResearchError, match="only sends credentials"):
        OpenRouter(env_path=env, directory=tmp_path / "out", ledger_path=tmp_path / "ledger.sqlite")
