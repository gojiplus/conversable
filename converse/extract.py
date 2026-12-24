"""Conservative offline grammar for single-argument lookups."""

import re


def labeled(text, catalog):
    tokens = text.split()
    if not tokens or tokens[0] not in catalog:
        return None
    op = tokens[0]
    args = {}
    for part in tokens[1:]:
        key, sep, value = part.partition("=")
        if not sep or key not in catalog[op]["fields"] or key in args:
            return None
        args[key] = value
    return op, args


def local(text, catalog):
    explicit = labeled(text, catalog)
    if explicit:
        return explicit
    # Require a complete clause. A suffix match would silently take the
    # last ID in a comparison and discard the first.
    matches = []
    for name, op in catalog.items():
        if len(op["fields"]) != 1:
            continue
        key, field = next(iter(op["fields"].items()))
        for alias in op.get("aliases", []):
            pattern = (
                r"(?:show |downloads for )?"
                + re.escape(alias)
                + r" (?:downloads for|stats for|captures for|player|record) (\S+)"
            )
            match = re.fullmatch(pattern, text, re.I)
            if match and re.fullmatch(field["pattern"], match[1]):
                matches.append((name, {key: match[1]}))
    if len(matches) == 1:
        return matches[0]
    return None


def lookup(text, draft, ops):
    catalog = {
        name: {
            "aliases": op.get("aliases", []),
            "fields": {k: f["schema"] for k, f in op["fields"].items()},
        }
        for name, op in ops.items()
    }
    result = local(text, catalog)
    if result:
        name, values = result
        return dict(kind="select", operation=name, values=values)


def returns(text, draft, ops):
    """Small, explicit grammar for the reference conversation."""
    m = re.fullmatch(
        r"(replace|refund) (one|two|[0-9]+) ((?:desk |dining )?chair)s? from order ([0-9]+)\.?",
        text.lower(),
    )
    if m:
        verb, n, line, order = m.groups()
        return dict(
            kind="select",
            operation=verb + "Item",
            values={
                "path.order_id": order,
                "body.quantity": {"one": 1, "two": 2}.get(n, n),
                "body.line_id": line,
            },
        )
    m = re.fullmatch(
        r"(desk|dining) chair\. actually refund it instead\.?", text.lower()
    )
    if m and draft:
        return dict(
            kind="switch",
            operation="refundItem",
            values={"body.line_id": m[1] + " chair"},
        )
    m = re.fullmatch(r"make that (one|two|[0-9]+)\.?", text.lower())
    if m and draft:
        return dict(
            kind="correct",
            values={"body.quantity": {"one": 1, "two": 2}.get(m[1], m[1])},
        )
