from unittest.mock import Mock

import pytest

from conversable import Agent
from conversable.bench import Benchmark


def make_reader(calls, authorize):
    def stock(sku: str, *, warehouse: str = "west") -> int:
        calls(sku, warehouse)
        return 12

    return Agent.from_readers(
        {"stock": stock}, authorize=authorize, context={"actor": "clerk"}
    )


def test_reader_uses_host_identity_defaults_and_deduplication():
    calls = Mock()
    authorize = Mock(return_value=True)
    agent = make_reader(calls, authorize)
    first = agent.chat({"id": "a", "text": "stock"}, "s", 0)
    assert first["action"]["field"] == "query.sku"
    calls.assert_not_called()
    turn = {
        "id": "b",
        "reply_to": first["trace_id"],
        "edit": {"kind": "set", "values": {"query.sku": "0007"}},
    }
    result = agent.chat(turn, "s", 1)
    assert result["reply"] == "12"
    assert result["action"]["receipt"]["value"] == 12
    assert agent.chat(turn, "s", 1) == result
    authorize.assert_called_once_with(
        "clerk", "stock", {"sku": "0007", "warehouse": "west"}
    )
    calls.assert_called_once_with("0007", "west")
    assert agent.compile_report()["live_ready"] == 1


@pytest.mark.parametrize("permission", [False, None, "yes", 1])
def test_denied(permission):
    calls = Mock()
    a = make_reader(calls, Mock(return_value=permission))
    result = a.chat({"id": "a", "text": "stock query.sku=0007"}, "s", 0)
    assert result["action"]["receipt"] == {"status": "denied"}
    calls.assert_not_called()


def test_no_execution_when_parsing_or_benchmarking():
    calls = Mock()
    authorize = Mock(return_value=True)
    agent = make_reader(calls, authorize)
    text = "stock query.sku=0007"
    goal = dict(operation="stock", arguments={"query.sku": "0007"})
    parsed = agent.parse([{"id": "a", "role": "user", "text": text}])
    assert parsed["drafts"][0]["arguments"] == goal["arguments"]
    case = dict(
        format="0.1",
        case_id="stock",
        family_id="stock",
        service="inventory",
        track="interactive",
        public={},
        world={},
        user=dict(opening=text, initial_goal=goal),
        limits=dict(user_turns=3, wall_seconds=10),
        oracle=dict(**goal, write=False),
    )
    result = Benchmark([case]).compare({"reader": agent})
    assert result.trials[0]["success"]
    calls.assert_not_called()
    authorize.assert_not_called()


def test_reject_write_and_invalid_output():
    def stock() -> int:
        return "private data"

    with pytest.raises(ValueError, match="only read"):
        Agent.from_readers(
            {"stock": stock},
            authorize=Mock(return_value=True),
            overlay={"version": "0.1", "operations": {"stock": {"effect": "write"}}},
        )
    a = Agent.from_readers({"stock": stock}, authorize=Mock(return_value=True))
    r = a.chat({"id": "a", "text": "stock"}, "s", 0)
    assert r["action"]["receipt"] == {"status": "invalid_result"}
    assert "private data" not in str(r)


def test_host_error_is_private():
    def stock() -> int:
        raise RuntimeError("internal details")

    a = Agent.from_readers({"stock": stock}, authorize=Mock(return_value=True))
    r = a.chat({"id": "a", "text": "stock"}, "s", 0)
    assert r["action"]["receipt"] == {"status": "unavailable"}
    assert "internal details" not in str(r)
