"""Render the public client ledger from the same field definitions used in trials."""

from collections import Counter
from pathlib import Path

from dialogues import OPS, service

from conversable.compiler import canonical, read

SOURCES = read(Path(__file__).with_name("original_sources.yaml")) | OPS


def describe(schema):
    kind = schema["type"]
    parts = [kind if isinstance(kind, str) else " or ".join(kind)]
    for key in (
        "format",
        "pattern",
        "minLength",
        "minimum",
        "maximum",
        "enum",
        "default",
    ):
        if key in schema:
            value = schema[key]
            parts.append(
                f"{key}={value if isinstance(value, str) else canonical(value)}"
            )
    return "`" + " ".join(parts).replace("|", "\\|") + "`"


def inventory():
    spec = service()
    operations = spec.operations
    if operations.keys() != SOURCES.keys():
        raise ValueError("source ledger and operations disagree")
    repos = {v["source"].split("@")[0] for v in SOURCES.values()}
    services = {v["service"] for v in SOURCES.values()}
    counts = Counter()
    rows = []
    for name, op in sorted(
        operations.items(), key=lambda x: SOURCES[x[0]]["service"].lower()
    ):
        meta = SOURCES[name]
        fields = []
        for key in op["order"]:
            schema = op["fields"][key]["schema"]
            fields.append(key.removeprefix("query.") + " " + describe(schema))
            kind = schema.get("format", schema["type"])
            counts[kind if isinstance(kind, str) else " or ".join(kind)] += 1
        repo, tail = meta["source"].split("@")
        revision, path = tail.split("/", 1)
        path, fn = path.split("#")
        url = f"https://github.com/{repo}/blob/{revision}/{path}"
        rows.append(
            f"| {meta['service']} | {name} | [{repo} · {fn}]({url}) | "
            f"{'<br>'.join(fields)} | {meta['result']} |"
        )
    lines = [
        "# Client contracts",
        "",
        f"{len(operations)} selected operations across "
        f"{len(services)} service labels from {len(repos)} repositories. "
        "Crossref with DataCite fallback is one label. Several services share a client.",
        "",
        f"{sum(counts.values())} input fields. "
        + ", ".join(f"{k} ({v})" for k, v in sorted(counts.items()))
        + ".",
        "",
        "All listed inputs are explicitly requested in these tasks. Defaults describe "
        "client behavior. A nullable field accepts an explicit null. Other client options "
        "are outside the projection. Bounds and patterns are fixture restrictions. "
        "The source links identify the inspected snapshots, including historical clients. "
        "The result column describes the client code. Scoring stops at a mock receipt.",
        "",
        "| Service | Operation | Client | Input constraints | Return type and scope |",
        "|---|---|---|---|---|",
        *rows,
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(inventory(), end="")
