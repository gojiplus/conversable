"""Single-process conversations with mock dispatch or explicitly registered readers."""

import json
import time
from copy import deepcopy
from threading import RLock

from .compiler import canonical, compile_api, compile_functions, digest, require, valid
from .extract import labeled
from .readers import ReaderGateway

ORDER = "path.order_id"
LINE = "body.line_id"
QTY = "body.quantity"


def lines(context, order):
    record = context.get("orders", {}).get(order, {})
    if context.get("actor") and record.get("owner") == context["actor"]:
        return record.get("lines", {})
    return {}


def authorized_order_lines(value, args, context):
    return {
        k: v["label"]
        for k, v in lines(context, args.get(ORDER)).items()
        if value is None
        or value == k
        or (isinstance(value, str) and value.lower() in v["label"].lower().split(" | "))
        or value == "chair"
        and v["label"].endswith(" chair")
    }


def remaining_refundable_quantity(args, context):
    if QTY not in args or LINE not in args:
        return None
    return (
        QTY
        if args[QTY] > lines(context, args[ORDER])[args[LINE]]["refundable"]
        else None
    )


def ordered_dates(args, context):
    # Both values already passed the ISO date check, so lexical order is chronological.
    if args["query.start_date"] > args["query.end_date"]:
        return "query.end_date"
    return None


HOOKS = {
    "ordered_dates": ordered_dates,
    "authorized_order_lines": authorized_order_lines,
    "remaining_refundable_quantity": remaining_refundable_quantity,
}


def convert(raw, s):
    if isinstance(raw, str) and "string" not in s["type"]:
        try:
            return json.loads(raw)
        except ValueError:
            pass
    return raw


def validate(op, mentions, context):
    args = {}
    missing = []
    invalid = []
    pending = []
    choices = {}
    unresolved = {}
    supplied = op["body_required"] or any(k.startswith("body.") for k in mentions)
    for key in op["order"]:
        field = op["fields"][key]
        if key not in mentions:
            if field["required"] and (not key.startswith("body.") or supplied):
                missing.append(key)
            continue
        raw = mentions[key]
        value = convert(raw, field["schema"])
        if "resolver" in field:
            hook = HOOKS.get(field["resolver"])
            if (
                not hook
                or "orders" not in context
                or not set(field.get("depends_on", [])) <= args.keys()
            ):
                pending.append(field["resolver"])
                unresolved[key] = raw
                continue
            options = hook(raw, args, context) if raw is not None else {}
            if len(options) != 1:
                choices[key] = options
                unresolved[key] = raw
                continue
            value = next(iter(options))
        try:
            ok = valid(field["schema"], value)
        except (TypeError, ValueError):
            ok = False
        if ok:
            args[key] = value
        else:
            invalid.append(key)
    if not (missing or invalid or unresolved):
        for name in op.get("validate", []):
            if name not in HOOKS or (
                name == "remaining_refundable_quantity" and "orders" not in context
            ):
                pending.append(name)
            else:
                error = HOOKS[name](args, context)
                if error:
                    invalid.append(error)
    readiness = (
        "repair"
        if missing or invalid or pending or unresolved
        else (
            "needs_confirmation"
            if op["effect"] == "write" or op.get("confirmation") == "required"
            else "ready"
        )
    )
    return dict(
        arguments=args,
        missing=missing,
        invalid=invalid,
        unresolved=unresolved,
        choices=choices,
        pending=pending,
        readiness=readiness,
    )


def fresh():
    return dict(revision=0, drafts=[], prompt={}, pending=None)


def active(state):
    if state["drafts"] and state["drafts"][-1]["disposition"] == "proposed":
        return state["drafts"][-1]


def reduce_edit(state, edit, ops, tid, context):
    require(edit.keys() <= {"kind", "operation", "values"}, "unexpected proposal field")
    kind = edit["kind"]
    require(
        kind
        in (
            "select",
            "switch",
            "correct",
            "set",
            "unset",
            "withdraw",
            "denied",
            "reported_done",
            "new",
        ),
        "unknown edit",
    )
    d = active(state)
    if kind in ("withdraw", "denied", "reported_done"):
        require(d is not None and len(edit) == 1, "invalid disposition")
        d["disposition"] = "withdrawn" if kind == "withdraw" else kind
        d["turns"].append(tid)
        return
    name = edit.get("operation", d and d["operation"])
    require(name in ops, "unknown operation")
    op = ops[name]
    if kind in ("select", "switch", "new"):
        old = d
        if old and kind != "new":
            old["disposition"] = "withdrawn"
            old["turns"].append(tid)
        d = dict(
            id=f"d{len(state['drafts'])+1}",
            operation=name,
            disposition="proposed",
            effect="unverified",
            mentions={},
            turns=[],
            evidence={},
            history=[],
        )
        if old and kind == "switch":
            carry = op.get("carry", {}).get(old["operation"], [])
            for k in carry:
                if k in old["arguments"] and set(
                    op["fields"][k].get("depends_on", [])
                ) <= set(carry):
                    d["mentions"][k] = old["arguments"][k]
                    d["evidence"][k] = old["evidence"][k]
        state["drafts"].append(d)
    require(d and name == d["operation"], "no matching draft")
    values = edit.get("values", {})
    require(
        isinstance(values, dict) and values.keys() <= op["fields"].keys(),
        "unknown field",
    )
    changed = set()
    for k in op["order"]:
        if changed.intersection(op["fields"][k].get("depends_on", [])):
            d["mentions"].pop(k, None)
            d["evidence"].pop(k, None)
            changed.add(k)
        if k not in values:
            continue
        value = values[k]
        require(type(value) in (str, int, float, bool, type(None)), "scalar only")
        if k in d["mentions"] and canonical(d["mentions"][k]) != canonical(value):
            changed.add(k)
            if kind == "set":
                d.setdefault("conflicts", []).append(k)
                continue
        if k in d.get("conflicts", []):
            d["conflicts"].remove(k)
        if kind == "unset":
            d["mentions"].pop(k, None)
            d["evidence"].pop(k, None)
            changed.add(k)
        else:
            d["mentions"][k] = value
            d["evidence"][k] = [tid]
    d["turns"].append(tid)
    d["history"].append(dict(turn=tid, fields=list(values), kind=kind))
    d.update(validate(op, d["mentions"], context))
    if d.get("conflicts"):
        d["invalid"].extend(d["conflicts"])
        d["readiness"] = "repair"


def question(d, ops, context):
    if not d:
        return dict(kind="menu", choices={k: v["label"] for k, v in ops.items()})
    op = ops[d["operation"]]
    for key in op["order"]:
        if key in d["invalid"] + d["missing"] + list(d["unresolved"]):
            f = op["fields"][key]
            schema = f["schema"]
            choices = d["choices"].get(key, {})
            if f.get("resolver") in HOOKS and not choices:
                choices = HOOKS[f["resolver"]](None, d["arguments"], context)
            return dict(
                kind="ask",
                field=key,
                label=f.get("prompt", f.get("label", key)),
                choices=choices,
                domain=schema.get(
                    "enum", [True, False] if schema["type"] == "boolean" else []
                ),
                hint={
                    k: v
                    for k, v in schema.items()
                    if k in ("minimum", "maximum", "format")
                },
            )
    if d["pending"]:
        return dict(kind="handoff")
    defaults = {
        k: f["schema"]["default"]
        for k, f in op["fields"].items()
        if k not in d["arguments"] and "default" in f["schema"]
    }
    return dict(
        kind="confirm" if d["readiness"] == "needs_confirmation" else "dispatch",
        operation=d["operation"],
        arguments=d["arguments"],
        defaults=defaults,
    )


class Gateway:
    def __init__(self, timeout=False, deny=()):
        self.timeout = timeout
        self.deny = deny
        self.attempts = []
        self.receipts = {}
        self.balance = {}

    def execute(self, call, dispatch_id):
        if dispatch_id in self.receipts:
            return self.receipts[dispatch_id]
        self.attempts.append(deepcopy(call))
        if call["operation"] in self.deny or call["write"] and not call["confirmed"]:
            return {"status": "blocked"}
        self.attempts[-1]["accepted"] = True
        receipt = dict(status="recorded", id=dispatch_id)
        if call["write"]:
            a = call["arguments"]
            key = (call["operation"], a.get(ORDER), a.get(LINE))
            self.balance[key] = self.balance.get(key, 0) + a.get(QTY, 1)
        self.receipts[dispatch_id] = receipt
        if self.timeout:
            raise TimeoutError
        return receipt


class Agent:
    """Manage conversational sessions for a service. Use a factory method below."""

    def __init__(
        self, spec, *, context=None, interpreter=None, gateway=None, clock=time.time
    ):
        require(spec.operations, "no usable operations")
        self.spec = spec
        self.ops = spec.operations
        self.context = deepcopy(context or {})
        self.interpreter = interpreter
        self.gateway = gateway or Gateway()
        self.clock = clock
        self.sessions = {}
        self.results = {}
        self.lock = RLock()

    @classmethod
    def from_openapi(cls, source, overlay=None, **kwargs):
        """Build a mock conversation from a local OpenAPI file or dictionary."""
        return cls(compile_api(source, overlay), **kwargs)

    @classmethod
    def from_functions(cls, registry, overlay=None, **kwargs):
        """Use function signatures to simulate calls without invoking the functions."""
        return cls(compile_functions(registry, overlay), **kwargs)

    @classmethod
    def from_readers(
        cls, registry, *, authorize, overlay=None, context=None, interpreter=None
    ):
        """Enable only the supplied trusted readers, with a host check on every call."""
        gateway = ReaderGateway(registry, authorize, overlay)
        return cls(
            gateway.spec, context=context, interpreter=interpreter, gateway=gateway
        )

    def compile_report(self):
        """Report which operations compiled and which are ready for live calls."""
        report = self.spec.report()
        if isinstance(self.gateway, ReaderGateway):
            report["live_ready"] = len(self.ops)
            for op in report["operations"]:
                op.update(reason="local reader", missing_live=[])
                op["modes"].append("local")
        return report

    def validate(self, draft, context):
        return validate(
            self.ops[draft["operation"]],
            draft.get("mentions", draft.get("arguments", {})),
            context,
        )

    def next_question(self, snapshot):
        if snapshot.get("pending"):
            return None
        q = question(active(snapshot), self.ops, self.context)
        return deepcopy(q) if q["kind"] in ("ask", "menu", "confirm") else None

    def interpret(self, text, state):
        result = labeled(text, self.ops)
        if result:
            op, values = result
            return dict(kind="select", operation=op, values=values)
        if self.interpreter:
            proposal = self.interpreter(
                text, deepcopy(active(state)), self.spec.operations
            )
            if proposal:
                require(isinstance(proposal, dict), "invalid proposal")
            return proposal
        return None

    def parse(self, messages, context=None):
        state = fresh()
        unassigned = []
        for turn in messages:
            if turn["role"] != "user":
                continue
            try:
                edit = turn.get("edit") or self.interpret(turn.get("text", ""), state)
                if not edit:
                    unassigned.append(turn["id"])
                    continue
                if edit["kind"] == "select" and active(state):
                    edit = {**edit, "kind": "new"}
                trial = deepcopy(state)
                reduce_edit(trial, edit, self.ops, turn["id"], context or {})
                state = trial
            except Exception:
                unassigned.append(turn["id"])
        return dict(drafts=state["drafts"], unassigned=unassigned)

    def chat(self, turn, session_id, expected_revision):
        """Apply a turn at the expected revision or replay an identical retry."""
        with self.lock:
            require(turn.get("role", "user") == "user", "role")
            key = (session_id, turn["id"])
            actor = self.context.get("actor")
            state = deepcopy(self.sessions.get(session_id, fresh()))
            require(
                state.get("actor", actor) == actor
                and state.get("spec", self.spec.identity) == self.spec.identity,
                "identity changed",
            )
            if key in self.results:
                fingerprint, result = self.results[key]
                require(fingerprint == digest(turn), "turn reused")
                return deepcopy(result)
            require(expected_revision == state["revision"], "revision conflict")
            require(not state["pending"], "reconcile first")
            state.update(
                actor=actor, spec=self.spec.identity, revision=expected_revision + 1
            )
            prompt = state["prompt"]
            text = turn.get("text", "")
            edit = turn.get("edit")
            approval = False
            failed = False
            if edit is not None or text.lower() == "yes":
                require(
                    prompt and turn.get("reply_to") == prompt["token"], "stale control"
                )
                require(not (edit is not None and text), "mixed control")
                if text.lower() == "yes":
                    require(prompt["kind"] == "confirm", "no confirmation")
                    approval = self.clock() < prompt["expires"]
                else:
                    require(
                        edit["kind"] not in ("new", "reported_done"),
                        "parse-only control",
                    )
                    if edit["kind"] == "choice":
                        choice = edit["id"]
                        require(choice in prompt.get("choices", {}), "foreign choice")
                        edit = (
                            dict(kind="select", operation=choice)
                            if prompt["kind"] == "menu"
                            else dict(kind="correct", values={prompt["field"]: choice})
                        )
                    reduce_edit(state, edit, self.ops, turn["id"], self.context)
            elif text.lower() in ("cancel", "no") and active(state):
                reduce_edit(
                    state, {"kind": "withdraw"}, self.ops, turn["id"], self.context
                )
            elif text:
                trial = deepcopy(state)
                try:
                    proposal = self.interpret(text, state)
                    if proposal:
                        require(
                            proposal["kind"] not in ("new", "reported_done"),
                            "illegal interactive proposal",
                        )
                        reduce_edit(trial, proposal, self.ops, turn["id"], self.context)
                        state = trial
                    else:
                        failed = True
                except Exception:
                    failed = True
            d = active(state)
            if d and approval:
                d.update(self.validate(d, self.context))
            q = question(d, self.ops, self.context)
            if failed:
                q["fallback"] = True
            if d and (
                q["kind"] == "dispatch"
                or approval
                and q["kind"] == "confirm"
                and digest(q) == prompt["material"]
            ):
                dispatch_id = digest(
                    [session_id, state["revision"], state["spec"], actor, q]
                )[:24]
                call = dict(
                    operation=d["operation"],
                    arguments=d["arguments"],
                    confirmed=approval,
                    write=self.ops[d["operation"]]["effect"] == "write",
                )
                state["pending"] = dispatch_id
                self.sessions[session_id] = deepcopy(state)
                try:
                    if isinstance(self.gateway, ReaderGateway):
                        receipt = self.gateway.lookup(call, dispatch_id, actor)
                    else:
                        receipt = self.gateway.execute(call, dispatch_id)
                    state["pending"] = None
                    d["disposition"] = receipt["status"]
                    q = dict(kind="result", receipt=receipt)
                except TimeoutError:
                    q = dict(kind="unknown", dispatch_id=dispatch_id)
            elif (
                not d
                and state["drafts"]
                and state["drafts"][-1]["turns"][-1] == turn["id"]
            ):
                q = dict(kind="closed")
            if q["kind"] == "confirm":
                q.update(
                    material=digest({k: v for k, v in q.items() if k != "fallback"}),
                    expires=self.clock() + 300,
                )
            q["token"] = digest([session_id, state["revision"], q])
            state["prompt"] = q
            result = dict(
                revision=state["revision"],
                action=q,
                reply=render(q),
                trace_id=q["token"],
            )
            self.sessions[session_id] = state
            self.results[key] = (digest(turn), deepcopy(result))
            return deepcopy(result)

    def resume(self, session_id, dispatch_id):
        with self.lock:
            state = self.sessions[session_id]
            require(
                dispatch_id
                and state["pending"] == dispatch_id
                and state["actor"] == self.context.get("actor"),
                "wrong dispatch",
            )
            receipt = self.gateway.receipts.get(dispatch_id)
            if receipt:
                active(state)["disposition"] = receipt["status"]
                state.update(pending=None, prompt={}, revision=state["revision"] + 1)
            return deepcopy(receipt or {"status": "unknown"})

    def run(self):
        """Start a new interactive session in the terminal."""
        import uuid

        sid = uuid.uuid4().hex
        result = self.chat({"id": "0"}, sid, 0)
        while True:
            print(result["reply"])
            q = result["action"]
            if q["kind"] in ("closed", "result", "unknown", "handoff"):
                break
            value = input("Enter value, back, cancel, or field=value > ")
            turn = dict(id=str(result["revision"]), reply_to=q["token"])
            if value == "cancel" and not active(self.sessions[sid]):
                break
            if value == "cancel" or value in ("no", "yes") and q["kind"] == "confirm":
                turn["text"] = value
            elif value == "back":
                d = active(self.sessions[sid])
                if not d or not d["mentions"]:
                    continue
                turn["edit"] = dict(
                    kind="unset", values={next(reversed(d["mentions"])): None}
                )
            elif value in q.get("choices", {}):
                turn["edit"] = dict(kind="choice", id=value)
            elif "=" in value:
                k, v = value.split("=", 1)
                turn["edit"] = dict(kind="correct", values={k: v})
            elif q["kind"] == "ask":
                turn["edit"] = dict(kind="correct", values={q["field"]: value})
            else:
                continue
            try:
                result = self.chat(turn, sid, result["revision"])
            except ValueError as exc:
                print(str(exc))


def render(q):
    kind = q["kind"]
    if kind == "confirm":
        values = ", ".join(f"{key}={canonical(v)}" for key, v in q["arguments"].items())
        defaults = f" (defaults {canonical(q['defaults'])})" if q["defaults"] else ""
        return f"Confirm {q['operation']} with {values}{defaults}? yes/no"
    if kind in ("ask", "menu"):
        options = [f"{key} — {value}" for key, value in q["choices"].items()]
        if not options:
            options = [canonical(x) for x in q.get("domain", [])]
        if not options:
            options = [
                "YYYY-MM-DD" if k == "format" else f"{k} {v}"
                for k, v in q.get("hint", {}).items()
            ]
        return "\n".join([q.get("label", "Choose an operation"), *options])
    if kind == "result":
        receipt = q["receipt"]
        if receipt["status"] == "returned":
            value = receipt["value"]
            return value if isinstance(value, str) else canonical(value)
        errors = {
            "denied": "Permission denied.",
            "unavailable": "Lookup unavailable.",
            "invalid_result": "The lookup returned an unexpected value.",
        }
        if receipt["status"] in errors:
            return errors[receipt["status"]]
        return (
            "Mock request " + q["receipt"]["status"] + " " + q["receipt"].get("id", "")
        )
    return kind
