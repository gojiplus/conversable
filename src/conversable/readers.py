"""Explicit local execution for trusted synchronous, read-only functions."""

import inspect
from copy import deepcopy
from typing import get_type_hints

from .compiler import compile_functions, read, require, scalar, schema_for, valid


class ReaderGateway:
    """Call only registered readers after the host approves the actual arguments."""

    def __init__(self, registry, authorize, overlay):
        require(callable(authorize), "supply an authorization callback")
        self.authorize = authorize
        self.readers = dict(registry)
        config = deepcopy(read(overlay)) if overlay is not None else {"version": "0.1"}
        operations = config.setdefault("operations", {})
        results = {}
        for name, fn in self.readers.items():
            require(
                not inspect.iscoroutinefunction(fn)
                and not inspect.isgeneratorfunction(fn)
                and not inspect.isasyncgenfunction(fn),
                "readers must be synchronous",
            )
            op = operations.setdefault(name, {})
            require(op.get("effect", "read") == "read", "only read operations allowed")
            op["effect"] = "read"
            op.setdefault("label", name.replace("_", " ").capitalize())
            annotation = get_type_hints(fn).get("return")
            require(annotation is not None, "declare a scalar return type")
            results[name] = scalar(schema_for(annotation), modern=True)
        self.spec = compile_functions(self.readers, config)
        require(
            self.spec.operations.keys() == self.readers.keys(),
            "unsupported reader signature",
        )
        self.results = results

    def lookup(self, call, dispatch_id, actor):
        name = call["operation"]
        if call["write"] or name not in self.readers:
            return {"status": "denied"}
        fn = self.readers[name]
        kwargs = {k.removeprefix("query."): v for k, v in call["arguments"].items()}
        try:
            bound = inspect.signature(fn).bind(**kwargs)
            bound.apply_defaults()
            if self.authorize(actor, name, deepcopy(bound.arguments)) is not True:
                return {"status": "denied"}
            value = fn(**bound.arguments)
            if not valid(self.results[name], value):
                return {"status": "invalid_result"}
        except Exception:
            # Host errors can contain private arguments or backend details.
            return {"status": "unavailable"}
        return {"status": "returned", "id": dispatch_id, "value": value}
