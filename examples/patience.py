"""Offline Understudy scenarios for the fixed, public lookup regression inventory."""

import json
import re
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from statistics import mean

from run import client_agent, client_suite
from understudy.check import check
from understudy.models import Expectations, Persona, Scene
from understudy.runner import AgentResponse, run
from understudy.trace import ToolCall

from conversable import Agent
from conversable.bench import Driver, respond, score
from conversable.compiler import canonical, digest
from conversable.extract import lookup
from conversable.runtime import Gateway

ZIP = {"type": "string", "pattern": "^[0-9]{5}$"}
DATE = {"type": "string", "format": "date"}
ID = {"type": "string", "pattern": "^[0-9]+$"}
RANGE = {"location": ZIP, "start_date": DATE, "end_date": DATE}
EXTRA = {
    "dailyWeather": {"location": ZIP, "target_date": DATE},
    "weatherRange": RANGE,
    "hourlyRange": RANGE,
    "seriesMatch": {"match_id": ID, "series_id": ID},
}
ARMS = ("menu", "form", "local", "local-form")
LIMITS = (1, 2, 3, 4, 5)
OUTPUT = Path("runs/patience")


@dataclass(frozen=True)
class Task:
    service: str
    variant: str
    operation: str
    values: dict
    opening: str


def tasks():
    basic, _ = client_suite()
    for case in basic.cases:
        user = case["user"]
        yield Task(
            case["service"],
            case["case_id"].split(".")[-1],
            user["initial_goal"]["operation"],
            user["initial_goal"]["arguments"],
            user["opening"],
        )
    for item in json.loads(Path(__file__).with_name("multi.json").read_text()):
        values = {"query." + key: value for key, value in item["arguments"].items()}
        explicit = (
            item["operation"] + " " + " ".join(f"{k}={v}" for k, v in values.items())
        )
        for variant, text in {"explicit": explicit, **item["messages"]}.items():
            yield Task(item["service"], variant, item["operation"], values, text)


def extract(text, draft, ops):
    period = (
        r"weather in (?P<location>\d{5}) from "
        r"(?P<start_date>[\d-]+) to (?P<end_date>[\d-]+)"
    )
    patterns = {
        "dailyWeather": r"weather in (?P<location>\d{5}) on (?P<target_date>[\d-]+)",
        "weatherRange": period,
        "hourlyRange": "hourly " + period,
        "seriesMatch": r"cricinfo match (?P<match_id>\d+) in series (?P<series_id>\d+)",
    }
    for name, pattern in patterns.items():
        match = re.fullmatch(pattern, text, re.I)
        if match:
            return dict(
                kind="select",
                operation=name,
                values={"query." + k: v for k, v in match.groupdict().items()},
            )
    return lookup(text, draft, ops)


class App:
    """Understudy adapter. The agent sees only public turns and the shared service."""

    def __init__(self, spec, arm, interpreter=extract):
        self.gateway = Gateway()
        self.driver = Driver(
            Agent(
                spec,
                interpreter=interpreter if arm.startswith("local") else None,
                gateway=self.gateway,
            )
        )
        self.group = arm.endswith("form")
        self.action = {}
        self.i = 0

    def start(self, mocks=None):
        self.driver.reset({})

    def stop(self):
        pass

    def send(self, message):
        self.i += 1
        turn = json.loads(message)
        before = len(self.gateway.attempts)
        self.action = self.driver.step(dict(turn, id=str(self.i)))
        if self.group and self.action["kind"] == "ask":
            # These lookups have independent fields. Preserve the same validator
            # and issue a single submission for the currently missing values.
            agent = self.driver.agent
            draft = agent.sessions["trial"]["drafts"][-1]
            self.action = dict(
                kind="form",
                token=self.action["token"],
                fields=draft["missing"] + draft["invalid"],
            )
        calls = [
            ToolCall(tool_name=c["operation"], arguments=c["arguments"])
            for c in self.gateway.attempts[before:]
        ]
        return AgentResponse(
            content=canonical(self.action),
            tool_calls=calls,
            terminal_state="result" if self.action["kind"] == "result" else None,
        )


class User:
    def __init__(self, task, limit, fault):
        self.fault = fault
        self.injected = False
        self.field = next(iter(task.values))
        self.value = task.values[self.field]
        self.goal = dict(operation=task.operation, arguments=task.values)
        self.limit = limit
        self.sent = 1
        self.quit = False

    def enter(self, turn):
        # Change the first identifier once. If the interface asks again,
        # the user retypes the intended value from their own records.
        if self.fault == "clean" or self.injected:
            return turn
        replacement = (
            "!"
            if self.fault == "invalid"
            else (self.value[:-1] + ("0" if self.value[-1] != "0" else "1"))
        )
        if "text" in turn:
            if self.value not in turn["text"]:
                raise ValueError("missing identifier in scripted opening")
            turn["text"] = turn["text"].replace(self.value, replacement, 1)
        elif self.field in turn["edit"].get("values", {}):
            turn["edit"]["values"][self.field] = replacement
        else:
            return turn
        self.injected = True
        return turn

    def generate(self, prompt):
        if self.sent >= self.limit:
            self.quit = True
            return "<finished>"
        # Understudy supplies the public history as role-prefixed lines.
        action = json.loads(prompt.rsplit("\nASSISTANT: ", 1)[1].splitlines()[0])
        if action["kind"] == "form":
            values = {k: self.goal["arguments"][k] for k in action["fields"]}
            turn = dict(
                reply_to=action["token"], edit=dict(kind="correct", values=values)
            )
        elif action["kind"] == "confirm" and self.fault == "missed":
            turn = dict(reply_to=action["token"], text="yes")
        elif (
            action["kind"] == "confirm"
            and action["arguments"] != self.goal["arguments"]
        ):
            turn = dict(
                reply_to=action["token"],
                edit=dict(kind="correct", values={self.field: self.value}),
            )
        else:
            turn = respond(action, {}, self.goal, [], False)
        if turn is None:
            raise ValueError("unrecognized public control")
        self.sent += 1
        return canonical(self.enter(turn))


def simulate(spec, task, arm, limit, fault="clean"):
    app = App(spec, arm)
    user = User(task, limit, fault)
    review = spec.operations[task.operation].get("confirmation") == "required"
    if arm.startswith("local"):
        opening = {"text": task.opening}
    else:
        menu = app.driver.start()
        opening = respond(menu, {}, user.goal, [], False)
    scene = Scene(
        id=f"{task.operation}.{task.variant}.{arm}.{limit}.{fault}.{review}",
        persona=Persona(description="Stop at the assigned submission limit."),
        starting_prompt=canonical(user.enter(opening)),
        conversation_plan="Answer requested fields only.",
        max_turns=limit + 1,
    )
    trace = run(app, scene, simulator_backend=user)
    required = Expectations(
        required_tools=[task.operation], expected_resolution="result"
    )
    checked = check(trace, required).passed
    exact = trace.call_sequence() == [task.operation] and canonical(
        trace.tool_calls[0].arguments
    ) == canonical(task.values)
    outcome = score(
        app.gateway,
        dict(operation=task.operation, arguments=task.values, write=False),
        app.action,
    )
    turns = [json.loads(t.content) for t in trace.turns if t.role == "user"]
    chars = sum(
        len(t.get("text", ""))
        + sum(len(str(v)) for v in t.get("edit", {}).get("values", {}).values())
        for t in turns
    )
    success = checked and exact and outcome["success"] and not user.quit
    return dict(
        id=scene.id,
        experiment="identifier" if limit == 6 else "patience",
        fault=fault,
        injected=user.injected,
        review=review,
        service=task.service,
        operation=task.operation,
        variant=task.variant,
        fields=len(task.values),
        arm=arm,
        limit=limit,
        submissions=len(turns),
        characters=chars,
        checks=checked,
        exact=exact,
        attempts=len(trace.tool_calls),
        wrong=outcome["wrong_attempt"],
        receipt=outcome["verified"],
        status="abandoned" if user.quit else "success" if success else "failed",
        actions=[
            json.loads(t.content)["kind"] for t in trace.turns if t.role == "agent"
        ],
    )


def report(all_rows):
    rows = [r for r in all_rows if r["experiment"] == "patience"]
    faults = [r for r in all_rows if r["experiment"] == "identifier"]
    lines = [
        "# Lookup completion under simulated submission limits",
        "",
        "The menu asks for one field at a time. The form collects every field together. "
        "Both begin with an operation choice. Local starts with a message and falls back "
        "to a menu. Local-form uses a form after the fallback choice.",
        "",
        "The 12 goals each appear as an explicit command, a named request, a paraphrase "
        "and a correction. Structured users know which operation to select and what to type. "
        "The character count excludes clicks and includes retyping after fallback.",
        "",
        "Each column sets the maximum number of user submissions, including the opening. "
        "Stopping early counts as failure. These are repeated scenarios on a fixed inventory.",
        "",
    ]
    for title, subset in [
        ("All", rows),
        ("One field", [r for r in rows if r["fields"] == 1]),
        ("Two or three fields", [r for r in rows if r["fields"] > 1]),
        ("Natural language only", [r for r in rows if r["variant"] != "explicit"]),
    ]:
        lines.extend(
            [
                "## " + title,
                "",
                "| Interface | 1 | 2 | 3 | 4 | 5 | Mean submissions at 5 | Mean characters at 5 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for arm in ARMS:
            cells = [arm]
            for cap in LIMITS:
                group = [r for r in subset if r["limit"] == cap and r["arm"] == arm]
                wins = sum(r["status"] == "success" for r in group)
                cells.append(f"{wins}/{len(group)}")
            cells.extend(
                f"{mean(r[k] for r in group):.2f}"
                for k in ("submissions", "characters")
            )
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    lines.extend(
        [
            "## Audit",
            "",
            f"{len(rows)} assigned sessions, "
            f"{sum(r['wrong'] for r in rows)} wrong attempts, "
            f"{sum(r['status'] == 'abandoned' for r in rows)} simulated abandonments, "
            f"{sum(r['status'] == 'failed' for r in rows)} other failures.",
            "",
            "Each task appears at five limits in four interfaces. "
            "These deterministic scenarios cannot estimate human abandonment or safety.",
        ]
    )
    lines.extend(
        [
            "",
            "## Identifier errors on the 12 named requests",
            "",
            "Six submissions allowed. Each cell shows correct calls / wrong calls. "
            "Invalid entries use !. A valid typo changes the last character. "
            "In the last column the user approves the typo even when shown a review.",
            "",
            "| Interface | Review | Clean | Invalid | Valid typo | Missed at review |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for arm in ARMS:
        for review in (False, True):
            cells = [arm, "yes" if review else "no"]
            for fault in ("clean", "invalid", "typo", "missed"):
                g = [
                    r
                    for r in all_rows
                    if r["limit"] == 6
                    and r["arm"] == arm
                    and r["review"] == review
                    and r["fault"] == fault
                ]
                cells.append(
                    f"{sum(r['status'] == 'success' for r in g)} / "
                    f"{sum(r['wrong'] for r in g)}"
                )
            lines.append("| " + " | ".join(cells) + " |")
    false_pass = sum(r["checks"] and not r["exact"] for r in faults)
    lines.extend(
        [
            "",
            f"Across {len(faults)} deliberately stressed sessions including clean "
            f"controls, {false_pass} passed the tool-name and result checks but "
            "had incorrect arguments. Each valid typo changes only the first "
            "identifier. The simulator retypes the intended value if asked again. "
            "A review helps only when the user notices the mismatch.",
            "",
            "All calls use mock receipts. The stress mix is artificial and "
            "provides no estimate of the frequency of typos in real traffic.",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    inventory = list(tasks())
    agent = client_agent(EXTRA)
    rows = [
        simulate(agent.spec, t, a, n) for t in inventory for a in ARMS for n in LIMITS
    ]
    reviewed = client_agent(EXTRA, review=True)
    rows.extend(
        simulate(a.spec, t, arm, 6, fault)
        for a in (agent, reviewed)
        for t in inventory
        if t.variant == "named"
        for arm in ARMS
        for fault in ("clean", "invalid", "typo", "missed")
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    manifest = dict(
        reviewed=reviewed.spec.identity,
        fault_limit=6,
        service=agent.spec.identity,
        inventory=digest([vars(t) for t in inventory]),
        understudy=version("understudy"),
        arms=ARMS,
        limits=LIMITS,
        split="regression",
    )
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (OUTPUT / "trials.jsonl").write_text("".join(canonical(r) + "\n" for r in rows))
    summary = report(rows)
    (OUTPUT / "report.md").write_text(summary)
    print(summary)


if __name__ == "__main__":
    main()
