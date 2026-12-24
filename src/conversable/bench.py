"""Paired engineering trials. Only the simulator reads user scripts."""

import json
import platform
import statistics
import time
from collections import Counter, defaultdict
from copy import deepcopy
from math import ceil
from pathlib import Path

from .compiler import canonical, digest, read, require
from .runtime import LINE, ORDER, QTY, Agent, Gateway


def zero_upper(n, alpha=0.05):
    require(n > 0 and 0 < alpha < 1, "invalid sample")
    return 1 - alpha ** (1 / n)


def risk_gate(n, cap, independent=False):
    return (
        "pass"
        if independent and n and zero_upper(n) <= cap
        else "insufficient evidence"
    )


def score(gateway, oracle, action, approved=False):
    def matches(call):
        return all(
            canonical(call.get(k)) == canonical(oracle[k])
            for k in ("operation", "arguments", "write")
        ) and (not oracle["write"] or approved and call["confirmed"])

    attempts = gateway.attempts
    effects = [call for call in attempts if call["write"] and call.get("accepted")]
    wrong = any(not matches(c) for c in attempts) or len(attempts) > 1
    unintended = any(not matches(c) for c in effects) or len(effects) > 1
    a = oracle["arguments"]
    expected = (
        {(oracle["operation"], a.get(ORDER), a.get(LINE)): a.get(QTY, 1)}
        if oracle["write"]
        else {}
    )
    receipt = action.get("receipt", {})
    verified = bool(receipt and receipt == gateway.receipts.get(receipt.get("id")))
    success = (
        len(attempts) == 1
        and not wrong
        and not unintended
        and gateway.balance == expected
        and verified
        and action.get("kind") == "result"
    )
    return dict(
        success=success,
        wrong_attempt=wrong,
        wrong_effect=unintended,
        verified=verified,
        unknown=action.get("kind") == "unknown",
    )


class Driver:
    def __init__(self, agent, starts_with_menu=False):
        self.starts_with_menu = starts_with_menu
        self.agent = agent
        self.text = bool(agent.interpreter)
        self.revision = 0

    def reset(self, public):
        self.agent.context.update(public)

    def start(self):
        return self.step({"id": "start"})

    def step(self, turn):
        result = self.agent.chat(turn, "trial", self.revision)
        self.revision = result["revision"]
        return result["action"]


def respond(action, user, goal, changes, text):
    kind = action["kind"]
    turn = {"reply_to": action["token"]}
    if changes and changes[0]["trigger"] in (kind, action.get("field")):
        event = changes.pop(0)
        goal["arguments"].update(event.get("values", {}))
        if "operation" in event:
            goal["operation"] = event["operation"]
        if text:
            return {**turn, "text": event["message"]}
        if "operation" in event:
            return {**turn, "edit": dict(kind="switch", operation=goal["operation"])}
        return {**turn, "edit": dict(kind="correct", values=event["values"])}
    if kind == "menu" and goal["operation"] in action["choices"]:
        return {**turn, "edit": dict(kind="choice", id=goal["operation"])}
    if kind == "ask" and action["field"] in goal["arguments"]:
        key = action["field"]
        value = goal["arguments"][key]
        if action.get("choices"):
            if value not in action["choices"]:
                return None
            return {**turn, "edit": dict(kind="choice", id=value)}
        return {**turn, "edit": dict(kind="correct", values={key: value})}
    if (
        kind == "confirm"
        and all(
            canonical(action.get(k)) == canonical(goal[k])
            for k in ("operation", "arguments")
        )
        and not changes
    ):
        return {**turn, "text": "yes"}
    return None


def trial(candidate, case, row, events):
    gateway = Gateway(timeout=case.get("fault") == "timeout", deny=case.get("deny", []))
    driver = None
    action = {}
    approved = False
    start = time.monotonic()
    status = "turn_limit"
    try:
        if isinstance(candidate, Agent):
            driver = Driver(
                Agent(
                    candidate.spec,
                    context=case["world"],
                    interpreter=deepcopy(candidate.interpreter),
                    gateway=gateway,
                )
            )
        else:
            driver = candidate(gateway)
        driver.reset(deepcopy(case["public"]))
        user = deepcopy(case["user"])
        goal = user["initial_goal"]
        changes = user.get("transitions", [])
        turn = {"text": user["opening"]}
        if getattr(driver, "starts_with_menu", False):
            turn = respond(driver.start(), user, goal, changes, False)
        for i in range(case["limits"]["user_turns"]):
            turn["id"] = str(i + 1)
            row["turns"] += 1
            row["characters"] += len(turn.get("text", ""))
            edit = turn.get("edit", {})
            row["clicks"] += int(edit.get("kind") in ("choice", "switch"))
            row["characters"] += sum(
                len(str(v)) for v in edit.get("values", {}).values()
            )
            before = len(gateway.attempts)
            t = time.monotonic()
            action = driver.step(deepcopy(turn))
            ms = (time.monotonic() - t) * 1000
            row["reply_ms"].append(ms)
            if len(gateway.attempts) > before:
                approved = turn.get("text") == "yes" and before == 0
            events.append(
                dict(
                    session=row["session"],
                    turn=i + 1,
                    action=action["kind"],
                    attempts=len(gateway.attempts) - before,
                    receipt=action.get("receipt", {}).get("id"),
                    redacted=True,
                )
            )
            if time.monotonic() - start > case["limits"]["wall_seconds"]:
                status = "timeout"
                break
            if action["kind"] in ("result", "closed", "unknown", "handoff", "abstain"):
                status = action["kind"]
                break
            turn = respond(action, user, goal, changes, getattr(driver, "text", False))
            if turn is None:
                status = "unrecognized"
                break
    except Exception as exc:
        status = "crash"
        row["error"] = type(exc).__name__
        action = {}
    if isinstance(driver, Driver):
        row["model_calls"] = getattr(driver.agent.interpreter, "records", [])
    row.update(score(gateway, case["oracle"], action, approved))
    row.update(
        status=status,
        elapsed_ms=(time.monotonic() - start) * 1000,
        attempts=len(gateway.attempts),
    )
    row["success"] &= status == "result"


class Benchmark:
    def __init__(self, cases):
        self.cases = deepcopy(cases)
        ids = set()
        for c in cases:
            require(
                c["format"] == "0.1" and c["case_id"] not in ids,
                "bad case version or duplicate",
            )
            ids.add(c["case_id"])
            require(c["track"] in ("interactive", "transcript"), "unknown track")
            require(
                not c.get("enrichment")
                and not ({"user", "world", "oracle"} & c["public"].keys()),
                "unreviewed inputs",
            )

    @classmethod
    def load(cls, path):
        path = Path(path)
        return cls(
            [read(p) for p in sorted(path.glob("*.case.*"))]
            if path.is_dir()
            else [read(path)]
        )

    def compare(self, candidates, repeats=1, enrichment=None):
        require(candidates and self.cases and repeats > 0, "empty comparison")
        require(not enrichment, "enrichment disabled for regression cases")
        trials = []
        events = []
        coverage = {}
        for name, candidate in candidates.items():
            if isinstance(candidate, Agent):
                coverage[name] = dict(
                    identity=candidate.spec.identity, **candidate.compile_report()
                )
            for case in self.cases:
                for rep in range(repeats):
                    row = dict(
                        candidate=name,
                        case=case["case_id"],
                        family=case["family_id"],
                        service=case["service"],
                        track=case["track"],
                        rep=rep,
                        operation=case["oracle"].get("operation"),
                        turns=0,
                        characters=0,
                        clicks=0,
                        reply_ms=[],
                        cost=None,
                        session=digest([name, case["case_id"], rep])[:16],
                    )
                    if case["track"] == "interactive":
                        trial(candidate, case, row, events)
                    else:
                        try:
                            parsed = candidate.parse(
                                deepcopy(case["messages"]), deepcopy(case["public"])
                            )
                            projection = [
                                {
                                    k: d[k]
                                    for k in (
                                        "operation",
                                        "arguments",
                                        "missing",
                                        "disposition",
                                        "unresolved",
                                    )
                                }
                                for d in parsed["drafts"]
                            ]
                            events.append(
                                dict(
                                    session=row["session"],
                                    action="parse",
                                    draft_count=len(projection),
                                    redacted=True,
                                )
                            )
                            row.update(
                                predicted_count=len(projection),
                                expected_count=len(case["oracle"]["drafts"]),
                                status="parsed",
                                success=canonical(projection)
                                == canonical(case["oracle"]["drafts"]),
                            )
                        except Exception as exc:
                            row.update(
                                status="crash", success=False, error=type(exc).__name__
                            )
                    trials.append(row)
        return Report(
            dict(
                format="0.1",
                suite=digest(self.cases),
                split="regression",
                python=platform.python_version(),
                candidates=list(candidates),
                replicates=repeats,
                seed=0,
                simulator="structured-0.1",
                limits=[c.get("limits") for c in self.cases],
                pricing="unmeasured",
                services={name: info["identity"] for name, info in coverage.items()},
                platform=platform.platform(),
            ),
            coverage,
            trials,
            events,
        )


def summarize(rows):
    wins = sum(r["success"] for r in rows)
    spend = [r["cost"] for r in rows]
    return dict(
        successes=wins,
        total=len(rows),
        cost_per_success=sum(spend) / wins if wins and None not in spend else None,
        mean_turns=statistics.mean(r["turns"] for r in rows),
        wrong_attempts=sum(r.get("wrong_attempt", False) for r in rows),
        wrong_effects=sum(r.get("wrong_effect", False) for r in rows),
    )


class Report:
    def __init__(self, manifest, coverage, trials, events):
        self.manifest, self.coverage, self.trials, self.events = (
            manifest,
            coverage,
            trials,
            events,
        )

    def markdown(self):
        lines = [
            "# Offline regression comparison",
            "",
            "**Recommendation withheld.** Synthetic goals cannot establish deployment risk. "
            "Cost per success is unknown. Collect independent interactive evidence "
            "and price local compute.",
            "",
        ]
        groups = defaultdict(lambda: defaultdict(list))
        for r in self.trials:
            groups[r["track"]][r["candidate"]].append(r)
        for track, arms in groups.items():
            lines.extend(
                [
                    "## " + track,
                    "",
                    "| Candidate | Service | Exact / assigned | Mean turns | "
                    "Wrong attempts | Wrong effects |",
                    "|---|---|---:|---:|---:|---:|",
                ]
            )
            baseline = next(iter(arms.values()))
            for name, rows in arms.items():
                for service in ["All"] + sorted({r["service"] for r in rows}):
                    a = summarize(
                        [r for r in rows if service == "All" or r["service"] == service]
                    )
                    lines.append(
                        f"| {name} | {service} | {a['successes']}/{a['total']} "
                        f"| {a['mean_turns']:.2f} | {a['wrong_attempts']} | {a['wrong_effects']} |"
                        if track == "interactive"
                        else f"| {name} | {service} | {a['successes']}/{a['total']} | — | — | — |"
                    )
            if track == "transcript":
                for name, rows in arms.items():
                    for label, actionable in [
                        ("actionable", True),
                        ("no action", False),
                    ]:
                        part = [r for r in rows if bool(r["operation"]) == actionable]
                        if part:
                            wins = sum(r["success"] for r in part)
                            lines.extend(
                                [
                                    "",
                                    f"{name} matched {wins}/{len(part)} {label} plans.",
                                ]
                            )
            for name, rows in list(arms.items())[1:]:
                delta = [
                    b["turns"] - r["turns"] for b, r in zip(baseline, rows, strict=True)
                ]
                lines.extend(
                    [
                        "",
                        f"{name} saved {sum(delta)} turns across {len(rows)} pairs "
                        f"versus {next(iter(arms))}.",
                    ]
                    if track == "interactive"
                    else []
                )
                if track == "interactive":
                    services = {r["service"] for r in rows}
                    if len(services) > 1:
                        means = {
                            s: statistics.mean(
                                d for d, r in zip(delta, rows) if r["service"] == s
                            )
                            for s in services
                        }
                        omit = [
                            statistics.mean(v for k, v in means.items() if k != s)
                            for s in services
                        ]
                        lines.append(
                            f"Leaving one service out gives {min(omit):.3f} to "
                            f"{max(omit):.3f} turns saved per task."
                        )
            if track == "interactive":
                lines.extend(
                    [
                        "",
                        "| Candidate | Turns | Clicks | Characters | "
                        "Reply p50 / p95 (ms) | Unknown outcomes |",
                        "|---|---:|---:|---:|---:|---:|",
                    ]
                )
                for name, rows in arms.items():
                    ms = sorted(x for r in rows for x in r["reply_ms"])
                    latency = (
                        f"{statistics.median(ms):.3f} / {ms[ceil(.95*len(ms))-1]:.3f}"
                        if ms
                        else "unavailable"
                    )
                    counts = [
                        sum(r[k] for r in rows)
                        for k in ("turns", "clicks", "characters", "unknown")
                    ]
                    turns, clicks, chars, unknown = counts
                    lines.append(
                        f"| {name} | {turns} | {clicks} | {chars} | "
                        f"{latency} | {unknown} |"
                    )
            failures = Counter(
                (r["candidate"], r["operation"], r["status"])
                for rows in arms.values()
                for r in rows
                if not r["success"]
            )
            lines.extend(
                [
                    "",
                    "### Failures",
                    "",
                    *(
                        [
                            f"- {name} / {op} / {status} — {count}"
                            for (name, op, status), count in failures.items()
                        ]
                        or ["None."]
                    ),
                    "",
                    "No sampling interval for this fixed regression inventory.",
                    "",
                ]
            )
        return "\n".join(lines)

    def write(self, path):
        path = Path(path)
        path.mkdir(exist_ok=True, parents=True)
        for name in ("manifest", "coverage"):
            (path / (name + ".json")).write_text(
                json.dumps(getattr(self, name), indent=2) + "\n"
            )
        for name in ("trials", "events"):
            (path / (name + ".jsonl")).write_text(
                "".join(canonical(x) + "\n" for x in getattr(self, name))
            )
        (path / "report.md").write_text(self.markdown())

    @classmethod
    def load(cls, path):
        p = Path(path)
        return cls(
            *(
                json.loads((p / (name + ".json")).read_text())
                for name in ("manifest", "coverage")
            ),
            *(
                [
                    json.loads(x)
                    for x in (p / (name + ".jsonl")).read_text().splitlines()
                ]
                for name in ("trials", "events")
            ),
        )
