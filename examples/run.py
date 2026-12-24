import json
from pathlib import Path

from clients import catalog, probes, rows
from direct import DirectMenu

from conversable import Agent
from conversable.bench import Benchmark, Driver
from conversable.extract import lookup, returns

HERE = Path(__file__).parent


def client_agent(extra=None, review=False):
    paths = {}
    configs = {}
    for service, _, op, key, pattern, *_ in rows:
        paths["/" + op] = {
            "get": {
                "operationId": op,
                "parameters": [
                    {
                        "in": "query",
                        "name": key,
                        "required": True,
                        "schema": {"type": "string", "pattern": "^" + pattern + "$"},
                    }
                ],
                "responses": {"200": {"description": "Mock"}},
            }
        }
        configs[op] = {"effect": "read", "aliases": [service]}
    for name, fields in (extra or {}).items():
        paths["/" + name] = {
            "get": {
                "operationId": name,
                "parameters": [
                    {"in": "query", "name": key, "required": True, "schema": schema}
                    for key, schema in fields.items()
                ],
                "responses": {"200": {"description": "Mock"}},
            }
        }
        configs[name] = {"effect": "read", "label": name}
        if {"start_date", "end_date"} <= fields.keys():
            configs[name]["validate"] = ["ordered_dates"]
    if review:
        for config in configs.values():
            config["confirmation"] = "required"
    return Agent.from_openapi(
        {"openapi": "3.1.0", "paths": paths}, {"version": "0.1", "operations": configs}
    )


def client_suite():
    menu = client_agent()
    cases = []
    for service, kind, text, want in probes():
        if want is None:
            continue
        op, args = want
        goal = {
            "operation": op,
            "arguments": {"query." + k: v for k, v in args.items()},
        }
        if kind == "explicit":
            text = (
                op
                + " "
                + next(iter(goal["arguments"]))
                + "="
                + next(iter(args.values()))
            )
        cases.append(
            dict(
                format="0.1",
                case_id=service + "." + kind,
                family_id=service,
                service=service,
                track="interactive",
                public={"actor": "fixture"},
                world={},
                user=dict(opening=text, initial_goal=goal),
                limits=dict(user_turns=5, wall_seconds=5),
                oracle=dict(**goal, write=False),
            )
        )
    return Benchmark(cases), menu


def transcript_suite():
    cases = []
    for service, kind, text, want in probes():
        drafts = []
        if want:
            op, args = want
            values = {"query." + k: v for k, v in args.items()}
            if kind == "explicit":
                text = text.replace(" ", " query.", 1)
            drafts = [
                dict(
                    operation=op,
                    arguments=values,
                    missing=[],
                    disposition="proposed",
                    unresolved={},
                )
            ]
        cases.append(
            dict(
                format="0.1",
                case_id=service + "." + kind,
                family_id=service,
                service=service,
                track="transcript",
                public={},
                messages=[dict(id="1", role="user", text=text)],
                oracle=dict(operation=want[0] if want else None, drafts=drafts),
            )
        )
    return Benchmark(cases)


def main():
    suite, menu = client_suite()
    transcript = transcript_suite().compare(
        {"labeled": menu, "local": Agent(menu.spec, interpreter=lookup)}
    )
    transcript.write("runs/transcript")
    print(transcript.markdown())
    results = suite.compare(
        {
            "menu": menu,
            "local": Agent(menu.spec, interpreter=lookup),
            "menu-first": lambda gateway: Driver(
                Agent(menu.spec, gateway=gateway), True
            ),
            "direct": lambda gateway: DirectMenu(gateway, catalog),
        }
    )
    results.write("runs/clients")
    print(results.markdown())
    a = Agent.from_openapi(HERE / "returns.yaml", HERE / "overlay.yaml")
    case = json.loads((HERE / "returns.json").read_text())
    results = Benchmark([case]).compare(
        {"menu": a, "local": Agent(a.spec, interpreter=returns)}
    )
    results.write("runs/returns")
    print(results.markdown())


if __name__ == "__main__":
    main()
