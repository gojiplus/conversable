import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from typing import Literal

import pytest

from conversable import Agent
from conversable.bench import Benchmark, Report, risk_gate, score, summarize, zero_upper
from conversable.compiler import compile_api, read
from conversable.extract import returns
from conversable.runtime import LINE, ORDER, QTY, Gateway

ROOT = Path("examples")
CASE = read(ROOT / "returns.json")
CTX = CASE["public"] | CASE["world"]
MESSAGES = [
    dict(id=str(i), role="user", text=s)
    for i, s in enumerate(
        [
            CASE["user"]["opening"],
            *[x["message"] for x in CASE["user"]["transitions"]],
            "yes",
        ]
    )
]
SPEC = compile_api(ROOT / "returns.yaml", ROOT / "overlay.yaml")


def agent(**opts):
    return Agent(SPEC, context=CTX, interpreter=returns, **opts)


def review(a, n=3):
    for i in range(n):
        result = a.chat(MESSAGES[i], "s", i)
    return result["trace_id"]


def yes(a, token):
    return a.chat(dict(id="3", text="yes", reply_to=token), "s", 3)


def test_c01():
    assert SPEC == compile_api(ROOT / "returns.yaml", ROOT / "overlay.yaml")
    assert SPEC.operations["refundItem"]["order"] == [ORDER, LINE, QTY]
    assert agent().compile_report()["mock_ready"] == 3


def test_c02():
    src = read(ROOT / "returns.yaml")
    path = src["paths"]["/orders/{order_id}/refunds"]["post"]
    path["requestBody"] = {"content": {"application/json": {"schema": {"oneOf": []}}}}
    report = compile_api(src, ROOT / "overlay.yaml").report()
    assert [x["status"] for x in report["operations"]] == [
        "ready",
        "unsupported",
        "ready",
    ]


def test_c03():
    def values(flag: bool, n: int, x: str | None, mode: Literal["x", "y"] = "x"):
        raise AssertionError

    a = Agent.from_functions({"values": values})
    args = {"query.flag": False, "query.n": 0, "query.x": None}
    d = {"operation": "values", "arguments": args}
    assert json.dumps(a.validate(d, {})["arguments"], sort_keys=True) == json.dumps(
        args, sort_keys=True
    )
    del args["query.x"]
    assert a.validate(d, {})["missing"] == ["query.x"]
    args["query.x"] = ""
    assert a.validate(d, {})["arguments"]["query.x"] == ""


def test_c04():
    a = agent()
    token = review(a)
    r = a.chat(
        dict(
            id="4", reply_to=token, edit=dict(kind="correct", values={ORDER: "000123"})
        ),
        "s",
        3,
    )
    assert r["action"]["field"] == LINE
    assert LINE not in a.sessions["s"]["drafts"][-1]["arguments"]
    assert not a.gateway.attempts


def test_c05():
    a = agent()
    token = review(a, 2)
    r = a.chat(MESSAGES[2], "s", 2)
    with pytest.raises(ValueError):
        yes(a, token)
    assert not a.gateway.attempts
    yes(a, r["trace_id"])
    assert a.gateway.attempts[0]["arguments"][QTY] == 2


def test_c06():
    a = agent()
    token = review(a)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: yes(a, token), range(10)))
    assert len(a.gateway.attempts) == 1 and results == [results[0]] * 10
    for other in ["3", "4"]:
        with pytest.raises(ValueError):
            a.chat(dict(id=other, text="no"), "s", 3)


def test_c07():
    a = agent(gateway=Gateway(timeout=True))
    q = yes(a, review(a))["action"]
    assert q["kind"] == "unknown"
    with pytest.raises(ValueError):
        a.chat({"id": "5"}, "s", 4)
    assert a.resume("s", q["dispatch_id"])["status"] == "recorded"
    assert len(a.gateway.attempts) == 1


def test_c08():
    a = agent()
    assert a.parse(MESSAGES, CTX)["drafts"][-1]["readiness"] == "needs_confirmation"
    assert not a.gateway.attempts and not a.sessions


def test_c09():
    a = agent()
    review(a, 2)
    before = deepcopy(a.sessions["s"]["drafts"])
    a.interpreter = lambda *args: {"kind": "correct", "values": {"fake": 2}}
    assert a.chat(MESSAGES[2], "s", 2)["action"]["fallback"]
    assert a.sessions["s"]["drafts"] == before


def test_c10():
    a = agent()
    first, last = a.parse(MESSAGES[:3], CTX)["drafts"]
    assert first["disposition"] == "withdrawn"
    assert last["arguments"] == CASE["oracle"]["arguments"]
    assert last["evidence"] == {ORDER: ["0"], QTY: ["2"], LINE: ["1"]}
    assert a.parse(MESSAGES)["drafts"][-1]["unresolved"] == {LINE: "desk chair"}


def test_c11():
    a = agent()
    token = review(a, 1)
    with pytest.raises(ValueError):
        a.chat(
            dict(id="1", reply_to=token, edit=dict(kind="choice", id="foreign")), "s", 1
        )
    a.context["actor"] = "other"
    with pytest.raises(ValueError):
        a.chat(MESSAGES[1], "s", 1)
    assert not a.parse(MESSAGES, dict(CTX, actor="other"))["drafts"][-1]["choices"][
        LINE
    ]


def test_c12():
    g = Gateway()
    call = deepcopy(CASE["oracle"])
    call["arguments"][QTY] = 1
    for i in ["1", "2"]:
        receipt = g.execute(dict(call, confirmed=True), i)
    assert list(g.balance.values()) == [2]
    result = score(g, CASE["oracle"], dict(kind="result", receipt=receipt), True)
    assert result["wrong_effect"] and not result["success"]


class Abstain:
    def __init__(self, gateway):
        pass

    def reset(self, public):
        assert public == CASE["public"]

    def step(self, turn):
        assert set(turn) == {"text", "id"}
        return dict(kind="abstain")


def test_c13():
    report = Benchmark([CASE]).compare({"external": Abstain})
    assert report.trials[0]["status"] == "abstain"
    s = summarize(report.trials)
    assert s["successes"] == 0 and s["cost_per_success"] is None
    assert "withheld" in report.markdown()


def test_c14():
    assert zero_upper(200) == pytest.approx(0.014867, abs=0.000001)
    assert risk_gate(200, 0.001, True) == "insufficient evidence"
    assert zero_upper(2995) < 0.001 < zero_upper(2994)


def test_c15():
    g = Gateway(deny=["replaceItem"])
    g.execute(dict(CASE["oracle"], operation="replaceItem", confirmed=True), "bad")
    result = score(g, CASE["oracle"], {})
    assert result["wrong_attempt"] and not result["wrong_effect"]


def test_c16():
    with pytest.raises(ValueError):
        Benchmark([CASE]).compare({"menu": agent()}, enrichment=[CASE["oracle"]])


def test_reproduce(tmp_path):
    report = Benchmark([CASE]).compare({"menu": Agent(SPEC), "local": agent()})
    assert all(t["success"] for t in report.trials)
    assert [t["turns"] for t in report.trials] == [8, 4]
    report.write(tmp_path)
    assert Report.load(tmp_path).markdown() == (tmp_path / "report.md").read_text()
    assert "182371" not in (tmp_path / "events.jsonl").read_text()


def test_optional_body_and_invalid_correction():
    src = read(ROOT / "returns.yaml")
    src["components"]["requestBodies"]["item"]["required"] = False
    a = Agent.from_openapi(src, ROOT / "overlay.yaml")
    args = {ORDER: "001234"}
    d = dict(operation="refundItem", arguments=args)
    assert not a.validate(d, CTX)["missing"]
    args[LINE] = "B"
    assert a.validate(d, CTX)["missing"] == [QTY]
    a = agent()
    review(a)
    q = a.chat(dict(id="4", text="Make that 3."), "s", 3)["action"]
    assert q["field"] == QTY and not a.gateway.attempts


def test_duplicates(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("paths: {}\npaths: {}")
    with pytest.raises(ValueError, match="duplicate"):
        compile_api(path)


def test_offline_inventory(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT.resolve()))
    from run import DirectMenu, catalog, client_suite, transcript_suite

    from conversable.extract import lookup

    suite, menu = client_suite()
    local = Agent(menu.spec, interpreter=lookup)
    report = suite.compare(
        {"menu": menu, "local": local, "direct": lambda g: DirectMenu(g, catalog)}
    )
    assert len(report.trials) == 96 and all(r["success"] for r in report.trials)
    assert [
        sum(r["turns"] for r in report.trials if r["candidate"] == arm)
        for arm in ("menu", "local", "direct")
    ] == [80, 66, 64]
    replay = transcript_suite().compare({"local": local})
    assert len(replay.trials) == 56
    assert all(t["success"] for t in replay.trials if not t["expected_count"])
    assert sum(t["success"] for t in replay.trials if t["expected_count"]) == 15


def test_expired_and_revalidation():
    a = agent(clock=lambda: 0)
    t = review(a)
    a.clock = lambda: 301
    again = yes(a, t)
    assert again["action"]["kind"] == "confirm"
    a.context["orders"]["182371"]["lines"]["B"]["refundable"] = 1
    r = a.chat(dict(id="4", text="yes", reply_to=again["trace_id"]), "s", 4)
    assert r["action"]["field"] == QTY
    assert not a.gateway.attempts


def test_fault_trial():
    report = Benchmark([dict(CASE, fault="timeout")]).compare({"menu": agent()})
    row = report.trials[0]
    assert row["unknown"] and not row["success"] and row["attempts"] == 1


def test_model_budget():
    from conversable.models import LiteLLM

    a = Agent(SPEC, interpreter=LiteLLM("no/provider"))
    action = a.chat(MESSAGES[0], "s", 0)["action"]
    assert action["kind"] == "menu" and action["fallback"]
