"""Compile a conservative scalar subset. Keep the canonical bytes as the source of truth."""

import hashlib
import inspect
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args, get_origin, get_type_hints

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError


def canonical(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class Unique(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError("duplicate key")
        return result


def read(value):
    if isinstance(value, (str, Path)):
        return yaml.load(Path(value).read_text(), Loader=Unique)
    return value


@dataclass(frozen=True)
class ServiceSpec:
    artifact: str

    @property
    def identity(self):
        return hashlib.sha256(self.artifact.encode()).hexdigest()

    @property
    def operations(self):
        return json.loads(self.artifact)["operations"]

    def report(self):
        rows = json.loads(self.artifact)["coverage"]
        return dict(
            discovered=len(rows),
            mock_ready=len(self.operations),
            live_ready=0,
            operations=rows,
        )


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def subset(node, allowed):
    unknown = [k for k in node if k not in allowed.split() and not k.startswith("x-")]
    require(not unknown, f"unsupported keys {unknown}")


def resolve(node, root, seen=()):
    if isinstance(node, list):
        return [resolve(v, root, seen) for v in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        ref = node["$ref"]
        require(
            len(node) == 1 and ref.startswith("#/") and ref not in seen,
            "remote, cyclic or modified reference",
        )
        target = root
        for key in ref[2:].split("/"):
            target = target[key.replace("~1", "/").replace("~0", "~")]
        return resolve(target, root, seen + (ref,))
    return {str(k): resolve(v, root, seen) for k, v in node.items()}


def valid(schema, value):
    canonical(value)
    return Draft202012Validator(schema, format_checker=FormatChecker()).is_valid(value)


def scalar(schema, modern):
    s = dict(schema)
    subset(
        s,
        "type title description example default enum nullable minimum maximum "
        "exclusiveMinimum exclusiveMaximum pattern minLength maxLength format",
    )
    t = s["type"]
    if isinstance(t, list):
        require(modern and len(t) == 2 and "null" in t, "unsupported union")
        t = next(x for x in t if x != "null")
    require(t in ("string", "integer", "number", "boolean"), "scalar required")
    if modern:
        require("nullable" not in s, "use null type")
    else:
        for flag in ("nullable", "exclusiveMinimum", "exclusiveMaximum"):
            require(type(s.get(flag, False)) is bool, "invalid boolean flag")
        if s.pop("nullable", False):
            s["type"] = [t, "null"]
        for key in ["Minimum", "Maximum"]:
            if s.pop("exclusive" + key, False):
                s["exclusive" + key] = s.pop(key.lower())
    require(
        "format" not in s or (t == "string" and s["format"] == "date"),
        "unsupported format",
    )
    Draft202012Validator.check_schema(s)
    for lo in ("minimum", "exclusiveMinimum", "minLength"):
        for hi in (
            ["maxLength"] if lo == "minLength" else ["maximum", "exclusiveMaximum"]
        ):
            if lo in s and hi in s:
                require(
                    s[lo] < s[hi] or (s[lo] == s[hi] and "exclusive" not in lo + hi),
                    "empty bounds",
                )
    if "enum" in s:
        require(all(valid(s, x) for x in s["enum"]), "invalid enum")
    if "default" in s:
        require(valid(s, s["default"]), "invalid default")
    return s


def operation(path, method, item, op, config, modern):
    require(method in ("get", "post"), "only GET and POST")
    subset(
        op,
        "summary description tags operationId parameters requestBody responses deprecated "
        "security externalDocs",
    )
    fields = {}

    def add(name, schema, required):
        require(type(required) is bool, "invalid required flag")
        fields[name] = dict(schema=scalar(schema, modern), required=required)

    for group in (item, op):
        seen = set()
        for p in group.get("parameters", []):
            subset(p, "in name description required schema example deprecated")
            loc = p["in"]
            key = loc + "." + p["name"]
            require(
                key not in seen and loc in ("path", "query"),
                "duplicate or unsupported parameter",
            )
            seen.add(key)
            require(loc != "path" or p.get("required") is True, "optional path")
            add(key, p["schema"], p.get("required", False))
    require(
        {"path." + x for x in re.findall(r"{([^}]+)}", path)}
        == {k for k in fields if k.startswith("path.")},
        "path mismatch",
    )
    body = op.get("requestBody")
    if body is not None:
        subset(body, "content required description")
        require(set(body["content"]) == {"application/json"}, "JSON only")
        media = body["content"]["application/json"]
        subset(media, "schema example examples")
        s = media["schema"]
        subset(s, "type properties required description title additionalProperties")
        require(
            s["type"] == "object" and s.get("additionalProperties", False) is False,
            "flat object required",
        )
        require(
            set(s.get("required", [])) <= s["properties"].keys(),
            "unknown required field",
        )
        for k, v in s["properties"].items():
            add("body." + k, v, k in s.get("required", []))
    subset(
        config, "label effect confirmation fields validate result_fields aliases carry"
    )
    for key, metadata in config.get("fields", {}).items():
        subset(metadata, "label resolver depends_on prompt sensitive")
        fields[key].update(metadata)
    order = []
    while len(order) < len(fields):
        for k, f in fields.items():
            if k not in order and set(f.get("depends_on", [])) <= set(order):
                order.append(k)
                break
        else:
            raise ValueError("cyclic or missing dependency")
    effect = config.get("effect", "unknown")
    require(effect in ("unknown", "read", "write"), "invalid effect")
    require(
        effect != "write" or config.get("confirmation", "required") == "required",
        "writes require confirmation",
    )
    responses = {k: v for k, v in op["responses"].items() if k.startswith("2")}
    for name in config.get("result_fields", []):
        require(bool(responses), "no success schema")
        for response in responses.values():
            scalar(
                response["content"]["application/json"]["schema"]["properties"][name],
                modern,
            )
    return {
        **config,
        "fields": fields,
        "order": order,
        "label": config.get("label", op.get("summary", path)),
        "body_required": bool(body and body.get("required")),
        "binding": [method, path],
        "effect": effect,
        "responses": responses,
        "description": op.get("description", ""),
    }


def compile_api(source, overlay=None):
    root = read(source)
    overlay = read(overlay) if overlay is not None else {"version": "0.1"}
    require(
        re.fullmatch(r"3\.[01]\.\d+", root["openapi"]) and overlay["version"] == "0.1",
        "version",
    )
    operations = {}
    rows = []
    seen = set()
    for path, raw in root["paths"].items():
        item = raw
        if "$ref" in raw:
            item = resolve(raw, root)
        for method, entry in item.items():
            if method not in "get post put patch delete head options trace".split():
                continue
            name = (
                entry.get("operationId")
                or method + "_" + digest(re.sub(r"{[^}]+}", "{}", path))[:12]
            )
            require(name not in seen, "duplicate operation ID")
            seen.add(name)
            row = dict(
                id=name,
                pointer=f"#/paths/{path.replace('~', '~0').replace('/', '~1')}/{method}",
                warning="" if entry.get("operationId") else "derived ID",
                modes=[],
                missing_live=["gateway", "authorization"],
            )
            rows.append(row)
            try:
                config = overlay.get("operations", {}).get(name, {})
                compiled = operation(
                    path,
                    method,
                    resolve({"parameters": item.get("parameters", [])}, root),
                    resolve(entry, root),
                    config,
                    root["openapi"].startswith("3.1"),
                )
                if method == "post" and compiled["effect"] == "unknown":
                    row.update(
                        status="needs_overlay",
                        reason="unknown effect",
                        repair="declare effect",
                    )
                else:
                    operations[name] = compiled
                    row.update(
                        status="ready",
                        reason="mock only",
                        repair="",
                        modes=["mock", "parse"],
                    )
            except (
                KeyError,
                TypeError,
                ValueError,
                SchemaError,
                StopIteration,
                AttributeError,
            ) as exc:
                row.update(
                    status="unsupported",
                    reason=str(exc)[:160],
                    repair="provide a scalar wrapper or fix the overlay",
                )
    require(overlay.get("operations", {}).keys() <= seen, "unknown overlay operation")
    for target in operations.values():
        for name, keys in target.get("carry", {}).items():
            require(name in seen and isinstance(keys, list), "unknown carry operation")
            if name in operations:
                origin = operations[name]["fields"]
                fields = target["fields"]
                require(
                    set(keys) <= origin.keys() & fields.keys(), "unknown carry field"
                )
                for key in keys:
                    require(
                        origin[key]["schema"]["type"] == fields[key]["schema"]["type"],
                        "incompatible carry type",
                    )
    return ServiceSpec(
        canonical(
            dict(
                compiler="0.1",
                locale="en",
                source=digest(root),
                overlay=digest(overlay),
                operations=operations,
                coverage=rows,
            )
        )
    )


def schema_for(t):
    if get_origin(t) is Literal:
        values = list(get_args(t))
        require(all(type(x) is type(values[0]) for x in values), "mixed Literal")
        return {**schema_for(type(values[0])), "enum": values}
    args = get_args(t)
    if len(args) == 2 and type(None) in args:
        s = schema_for(next(x for x in args if x is not type(None)))
        s["type"] = [s["type"], "null"]
        if "enum" in s:
            s["enum"].append(None)
        return s
    return {
        "type": {str: "string", int: "integer", float: "number", bool: "boolean"}.get(
            t, "unsupported"
        )
    }


def compile_functions(registry, overlay=None):
    paths = {}
    for name, fn in registry.items():
        params = []
        hints = get_type_hints(fn)
        for key, p in inspect.signature(fn).parameters.items():
            require(
                p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY),
                "keyword parameters required",
            )
            schema = schema_for(hints.get(key))
            required = p.default is p.empty
            if not required:
                schema["default"] = p.default
            params.append(
                dict(name=key, **{"in": "query"}, required=required, schema=schema)
            )
        paths["/" + name] = {
            "get": dict(operationId=name, parameters=params, responses={"200": {}})
        }
    spec = compile_api(dict(openapi="3.1.0", paths=paths), overlay)
    obj = json.loads(spec.artifact)
    for key, op in obj["operations"].items():
        op["binding"] = ["callable", key]
    return ServiceSpec(canonical(obj))
