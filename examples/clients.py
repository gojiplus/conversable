"""Paired offline transcript probes. Only the public catalog goes to parsers."""

import json
from pathlib import Path

from conversable.extract import labeled, local

rows = json.loads(Path(__file__).with_suffix(".json").read_text())
catalog = {
    op: {"aliases": [service], "fields": {key: {"pattern": pattern}}}
    for service, _, op, key, pattern, *_ in rows
}


def probes():
    for service, _, op, key, _, value, clear, indirect, other in rows:
        goal = (op, {key: value})
        for kind, text, want in [
            ("explicit", f"{op} {key}={value}", goal),
            ("named", clear, goal),
            ("paraphrase", indirect, goal),
            ("negated", "Do not " + clear, None),
            ("ambiguous", clear + " or " + other, None),
            ("comparison", clear + " versus " + clear.replace(value, other), None),
            ("correction", clear + " instead of " + other, goal),
        ]:
            yield service, kind, text, want


if __name__ == "__main__":
    for service, kind, text, want in probes():
        print(
            service,
            kind,
            *[int(parser(text, catalog) == want) for parser in (labeled, local)],
            text,
        )
