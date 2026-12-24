"""Two independent lookups in one Understudy conversation, using a shared catalog."""

import json
import re
from pathlib import Path
from statistics import mean
from time import perf_counter_ns

from patience import EXTRA, App, extract, tasks
from run import client_agent
from understudy.check import check
from understudy.models import Expectations, Persona, Scene
from understudy.runner import run

from conversable.bench import respond
from conversable.compiler import canonical, digest, read

HERE = Path(__file__).parent
CAT = read(HERE / "catalog.yaml")
OPS = CAT["operations"]
ARMS = ("menu", "form", "local", "local-form")
OUT = Path("runs/dialogues")


def service():
    schemas = dict(EXTRA)
    for name, op in OPS.items():
        schemas[name] = {
            key: CAT["domains"][s] if isinstance(s, str) else s
            for key, s in op["fields"].items()
        }
    return client_agent(schemas).spec


def parse_request(text, draft, ops):
    for name, meta in OPS.items():
        match = re.fullmatch(meta["match"], text)
        if match:
            return dict(
                kind="select",
                operation=name,
                values={"query." + k: v for k, v in match.groupdict().items()},
            )
    return extract(text, draft, ops)


def requests():
    for pair in read(HERE / "requests.json"):
        yield [
            dict(
                operation=item["op"],
                text=item["say"],
                arguments={"query." + k: v for k, v in item["values"].items()},
            )
            for item in pair
        ]
    basic = {
        t.operation: dict(operation=t.operation, text=t.opening, arguments=t.values)
        for t in tasks()
        if t.variant == "named"
    }
    for left, right in [
        ("datasetDownloads", "recordDownloads"),
        ("pythonDownloads", "rDownloads"),
        ("dailyWeather", "weatherRange"),
        ("player", "seriesMatch"),
        ("search", "hubDownloads"),
        ("hourlyRange", "videoStats"),
    ]:
        yield [basic[left], basic[right]]


class Conversation(App):
    def __init__(self, spec, arm):
        super().__init__(spec, arm, parse_request)
        self.structured = not arm.startswith("local")
        self.times = []

    def send(self, message):
        start = perf_counter_ns()
        result = super().send(message)
        # Each goal ends with its own receipt. The user decides whether to
        # continue. The adapter never receives the number of remaining goals.
        if result.terminal_state:
            result.terminal_state = None
            if self.structured:
                self.action["next"] = self.driver.step({"id": f"menu-{self.i}"})
                result.content = canonical(self.action)
        self.times.append((perf_counter_ns() - start) / 1e6)
        return result


class Shopper:
    def __init__(self, pair, limit):
        self.pair = pair
        self.limit = limit
        self.sent = 0
        self.index = 0
        self.quit = False

    def reply(self, action):
        if self.sent >= self.limit:
            self.quit = True
            return "<finished>"
        goal = self.pair[self.index]
        if not action:
            turn = {"text": goal["text"]}
        elif action["kind"] == "form":
            values = {k: goal["arguments"][k] for k in action["fields"]}
            turn = dict(
                reply_to=action["token"], edit=dict(kind="correct", values=values)
            )
        else:
            turn = respond(action, {}, goal, [], False)
            if turn is None:
                raise ValueError("unsupported question")
        self.sent += 1
        return canonical(turn)

    def generate(self, prompt):
        action = json.loads(prompt.rsplit("\nASSISTANT: ", 1)[1].splitlines()[0])
        if action["kind"] == "result":
            self.index += 1
            if self.index == len(self.pair):
                return "<finished>"
            action = action.get("next")
        return self.reply(action)


def trial(spec, pair, arm, limit, style="named"):
    app = Conversation(spec, arm)
    user = Shopper(pair, limit)
    initial = app.driver.start() if app.structured else None
    names = [g["operation"] for g in pair]
    scene = Scene(
        id=".".join([style, *names, arm, str(limit)]),
        persona=Persona.COOPERATIVE,
        starting_prompt=user.reply(initial),
        conversation_plan="Answer questions in order.",
        max_turns=limit + 1,
    )
    trace = run(app, scene, simulator_backend=user)
    tools = check(trace, Expectations(required_tools=names)).passed
    calls = trace.tool_calls
    receipts = [
        json.loads(t.content)["receipt"]
        for t in trace.turns
        if t.role == "agent" and json.loads(t.content)["kind"] == "result"
    ]
    exact = [
        i < len(pair)
        and c.tool_name == pair[i]["operation"]
        and canonical(c.arguments) == canonical(pair[i]["arguments"])
        and i < len(receipts)
        and receipts[i].get("status") == "recorded"
        and receipts[i] == app.gateway.receipts.get(receipts[i].get("id"))
        for i, c in enumerate(calls)
    ]
    success = (
        tools
        and len(calls) == len(pair) == len(receipts) == len(app.gateway.attempts)
        and all(exact)
    )
    inputs = [json.loads(t.content) for t in trace.turns if t.role == "user"]
    return dict(
        id=scene.id,
        style=style,
        arm=arm,
        limit=limit,
        goals=names,
        turns=len(inputs),
        characters=sum(
            len(t.get("text", ""))
            + sum(
                (
                    len(v)
                    if isinstance(v, str)
                    else len(canonical(v)) if type(v) in (float, int) else 0
                )
                for v in t.get("edit", {}).get("values", {}).values()
            )
            for t in inputs
        ),
        matched=sum(exact),
        wrong=not all(exact),
        success=success,
        abandoned=user.quit,
        actions=[
            json.loads(t.content)["kind"] for t in trace.turns if t.role == "agent"
        ],
        latency_ms=app.times,
        cost=None,
        naturalness=None,
    )


def summary(all_rows):
    complete = [r for r in all_rows if r["style"] == "rephrased" and r["limit"] == 10]
    menus = [r for r in complete if r["arm"] == "menu"]
    local = [r for r in complete if r["arm"] == "local"]
    misses = sum(r["actions"].count("menu") for r in local)
    total = sum(len(r["goals"]) for r in local)
    within_four = sum(r["turns"] <= 4 and r["success"] for r in menus)
    longest = max(r["turns"] for r in menus)
    lines = [
        "# Two requests per conversation",
        "",
        "Each session has two independent read requests. Both must match in order, "
        "including typed arguments and mock receipts. A partial session earns one "
        "matched goal if its first lookup was correct.",
        "",
        "## What the submission limit measures",
        "",
        f"The guided menu needs two selections plus one answer per field. Only "
        f"{within_four}/{len(menus)} pairs fit in four submissions. The longest "
        f"takes {longest}. The simulated user knows which choices to make.",
        "",
        f"The example grammar fell back to the menu on {misses}/{total} rephrased "
        "requests. Each miss costs one extra message. This measures the coverage "
        "of the patterns in this example. Other grammars can give different results.",
        "",
        "## Named requests",
        "",
        "| Submission cap | Interface | Full sessions | Matched goals | Wrong attempts "
        "(sessions) | Mean submissions | Mean characters |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    header = lines[-2:]
    for style in ("named", "rephrased"):
        if style == "rephrased":
            lines.extend(["", "## Same goals, different wording", "", *header])
        rows = [r for r in all_rows if r["style"] == style]
        append_table(lines, rows)
    return end_report(lines)


def append_table(lines, rows):
    for limit in sorted({r["limit"] for r in rows}):
        for arm in ARMS:
            part = [r for r in rows if r["limit"] == limit and r["arm"] == arm]
            wins = sum(r["success"] for r in part)
            hits = sum(r["matched"] for r in part)
            wrong = sum(r["wrong"] for r in part)
            lines.append(
                f"| {limit} | {arm} | {wins}/{len(part)} | {hits}/{2*len(part)} | "
                f"{wrong} | {mean(r['turns'] for r in part):.2f} | "
                f"{mean(r['characters'] for r in part):.2f} |"
            )


def end_report(lines):
    lines.extend(
        [
            "",
            "The menu asks for one field per submission. The form groups "
            "independent fields. Both begin with a selection. Local accepts a message "
            "first and uses the menu on a miss. Local-form groups outstanding fields.",
            "",
            "The same scripted goals recur at every cap. The local grammar was written "
            "alongside these examples. This measures behavior on known templates. "
            "It does not estimate performance on unseen requests or human satisfaction. "
            "No live results, model spending or human ratings were collected.",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    spec = service()
    alternatives = read(HERE / "rephrasings.json")
    alternatives.update(
        {t.operation: t.opening for t in tasks() if t.variant == "paraphrase"}
    )
    pairs = list(requests())
    rephrased = [
        [dict(goal, text=alternatives[goal["operation"]]) for goal in pair]
        for pair in pairs
    ]
    inventory = {"named": pairs, "rephrased": rephrased}
    rows = [
        trial(spec, pair, arm, cap, style)
        for style, group in inventory.items()
        for pair in group
        for arm in ARMS
        for cap in (2, 3, 4, 6, 8, 10)
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "trials.jsonl").write_text("".join(canonical(r) + "\n" for r in rows))
    (OUT / "manifest.json").write_text(
        canonical(
            dict(
                service=spec.identity,
                cases=digest(inventory),
                catalog=digest(CAT),
                split="regression",
                format="0.1",
            )
        )
        + "\n"
    )
    (OUT / "coverage.json").write_text(json.dumps(spec.report(), indent=2) + "\n")
    report = summary(rows)
    (OUT / "report.md").write_text(report)
    print(report)


if __name__ == "__main__":
    main()
