"""Integration checks run separately so the core remains usable on Python 3.11."""

import json
from pathlib import Path

import patience as study
import pytest


@pytest.fixture(scope="module")
def trials(tmp_path_factory):
    destination = tmp_path_factory.mktemp("patience")
    old = study.OUTPUT
    try:
        study.OUTPUT = destination
        study.main()
    finally:
        study.OUTPUT = old
    rows = [
        json.loads(line)
        for line in (destination / "trials.jsonl").read_text().splitlines()
    ]
    assert study.report(rows) == (destination / "report.md").read_text()
    snapshot = Path(__file__).resolve().parents[1] / "reports" / "patience.md"
    assert study.report(rows) == snapshot.read_text()
    return rows


def test_schedule_and_budget(trials):
    assert len(trials) == len({r["id"] for r in trials}) == 960 + 384
    for r in trials:
        assert len(r["actions"]) == r["submissions"] <= r["limit"]
        if r["status"] == "abandoned":
            assert r["submissions"] == r["limit"] and not r["attempts"]
        if r["status"] == "success":
            assert r["exact"] and r["checks"] and r["receipt"] and r["attempts"] == 1
        if r["fault"] != "clean":
            assert r["injected"]


def test_independent_completion_counts(trials):
    clean = [r for r in trials if r["experiment"] == "patience"]
    for arm in study.ARMS:
        for r in clean:
            if r["arm"] != arm:
                continue
            if arm == "menu":
                expected = 1 + r["fields"]
            elif arm == "form":
                expected = 2
            elif r["variant"] == "explicit" or (
                r["variant"] == "named" and r["service"] != "huggingface"
            ):
                expected = 1
            else:
                expected = 3 if arm == "local-form" else 2 + r["fields"]
            assert r["status"] == ("success" if expected <= r["limit"] else "abandoned")


def test_name_match_is_insufficient(trials):
    rows = {r["id"]: r for r in trials}
    typo = rows["recordDownloads.named.local.6.typo.False"]
    assert typo["checks"] and typo["receipt"] and not typo["exact"]
    assert typo["wrong"] and typo["status"] == "failed"
    reviewed = rows["recordDownloads.named.local.6.typo.True"]
    assert reviewed["actions"] == ["confirm", "confirm", "result"]
    assert reviewed["status"] == "success"
    assert rows["recordDownloads.named.local.6.missed.True"]["wrong"]


def test_no_script_or_oracle_on_wire(monkeypatch):
    seen = []
    original = study.App.send

    def capture(self, message):
        seen.append(json.loads(message))
        return original(self, message)

    monkeypatch.setattr(study.App, "send", capture)
    task = next(
        t
        for t in study.tasks()
        if t.operation == "weatherRange" and t.variant == "paraphrase"
    )
    study.simulate(study.client_agent(study.EXTRA).spec, task, "local-form", 3)
    assert seen[0] == {"text": task.opening}
    assert seen[1]["edit"] == {"kind": "choice", "id": task.operation}
    assert seen[2]["edit"] == {"kind": "correct", "values": task.values}
    assert all(set(t) <= {"text", "reply_to", "edit"} for t in seen)
