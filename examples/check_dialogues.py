"""Validate the typed projections independently of the interface results."""

import json
import re
from pathlib import Path

import dialogues as study
import pytest
from inventory import SOURCES, inventory

from conversable import Agent
from conversable.compiler import canonical

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def test_coverage():
    agent = Agent(study.service())
    goals = [g for pair in study.requests() for g in pair]
    assert len(goals) == len(agent.ops) == 36
    assert {g["operation"] for g in goals} == agent.ops.keys() == SOURCES.keys()
    for g in goals:
        check = agent.validate(g, {})
        assert check["readiness"] == "ready", g
        assert canonical(check["arguments"]) == canonical(g["arguments"])
    for name, meta in study.OPS.items():
        assert re.compile(meta["match"]).groupindex.keys() <= meta["fields"].keys()
    assert inventory() == (REPORTS / "clients.md").read_text()


@pytest.mark.parametrize(
    "operation,key,invalid",
    [
        ("videos", "max_results", 501),
        ("videos", "max_results", False),
        ("videos", "type", "movie"),
        ("channelReport", "start_date", "2023-02-29"),
        ("airDates", "end_date", "2024-07-31"),
        ("coverage", "lat", -90.1),
        ("timezone", "lng", 181),
        ("walk", "alternatives", 0),
        ("batchDetails", "batch_id", 41),
        ("dailyWeather", "location", "2139"),
        ("wikiSummary", "language", "not-a-language"),
        ("packageFunding", "version", ""),
        ("ocrStatus", "taskId", ["000421"]),
        ("wikiSearch", "limit", 1.5),
    ],
)
def test_invalid_values_cannot_dispatch(operation, key, invalid):
    agent = Agent(study.service())
    goal = next(
        g for pair in study.requests() for g in pair if g["operation"] == operation
    )
    values = goal["arguments"] | {"query." + key: invalid}
    menu = agent.chat({"id": "start"}, "demo", 0)
    turn = dict(
        id="1",
        reply_to=menu["trace_id"],
        edit=dict(kind="select", operation=operation, values=values),
    )
    if isinstance(invalid, list):
        with pytest.raises(ValueError):
            agent.chat(turn, "demo", 1)
    else:
        result = agent.chat(turn, "demo", 1)
        assert result["action"]["field"] == "query." + key
    assert not agent.gateway.attempts


def test_sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "OUT", tmp_path)
    study.main()
    rows = [
        json.loads(line)
        for line in (tmp_path / "trials.jsonl").read_text().splitlines()
    ]
    assert len({row["id"] for row in rows}) == len(rows) == 864
    sizes = {
        goal["operation"]: len(goal["arguments"])
        for pair in study.requests()
        for goal in pair
    }
    for row in rows:
        if row["arm"] == "menu" or (
            row["style"] == "rephrased" and row["arm"] == "local"
        ):
            expected = sum(1 + sizes[name] for name in row["goals"])
            if row["arm"] == "local":
                expected += len(row["goals"])
            assert row["turns"] == min(expected, row["limit"])
            assert row["success"] == (expected <= row["limit"])
        assert row["turns"] <= row["limit"]
        assert len(row["latency_ms"]) == row["turns"]
        assert row["success"] == (row["matched"] == 2 and not row["wrong"])
        if row["arm"] == "form":
            assert row["turns"] == min(4, row["limit"])
        if row["limit"] == 10:
            assert row["success"]
    assert study.summary(rows) == (REPORTS / "dialogues.md").read_text()
