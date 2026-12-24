# Conversable

[![CI](https://github.com/gojiplus/conversable/actions/workflows/ci.yml/badge.svg)](https://github.com/gojiplus/conversable/actions/workflows/ci.yml)
[![Docs](https://github.com/gojiplus/conversable/actions/workflows/docs.yml/badge.svg)](https://gojiplus.github.io/conversable/)
[![Python](https://img.shields.io/badge/python-3.13%2B-blue)](https://github.com/gojiplus/conversable/blob/main/pyproject.toml)

<!-- SPHINX-START -->

Build a conversational interface for a Python function or an OpenAPI service. Conversable turns typed arguments into questions, checks each answer, and keeps track of corrections. You can use the terminal menu or connect the same conversation to your own app. The guided interface works without a language model.

## Try a lookup

Install from the repository with Python 3.13 or newer.

```sh
pip install git+https://github.com/gojiplus/conversable.git
```

Save this as `stock.py` and run `python stock.py`.

```python
from conversable import Agent


def stock(sku: str) -> int:
    return {"0007": 12, "0008": 0}.get(sku, 0)


agent = Agent.from_readers(
    {"stock": stock},
    authorize=lambda actor, operation, arguments: actor == "clerk",
    context={"actor": "clerk"},
)
agent.run()
```

Choose `stock`, then enter `0007`. Conversable keeps the leading zeros because the function expects a string. The function returns the integer `12`. The [full example](https://github.com/gojiplus/conversable/blob/main/examples/stock.py) adds a custom question and a warehouse default.

The actor above is a fixture. In an application, supply the authenticated actor from the host. Use a separate agent for each actor. Register only trusted synchronous functions that perform reads. Conversable cannot tell whether a function changes external state. The authorization callback receives the actor, registered operation name and bound keyword arguments including defaults. Only a literal `True` permits the call. The scalar return annotation determines the allowed result type. Return only values approved for display.

## Choose how to connect your service

| Entry point | Behavior |
|---|---|
| `Agent.from_readers(registry, authorize=...)` | Calls the registered Python reader after validation and authorization. |
| `Agent.from_functions(registry)` | Uses the signatures for a mock conversation. Leaves functions uncalled. |
| `Agent.from_openapi(source, overlay=None)` | Builds a mock conversation from a local OpenAPI 3.0 or 3.1 file or dictionary. |

Use scalar annotations such as `str`, `int`, `float`, `bool` and `Literal`. A default allows omission. A nullable annotation allows an explicit null. Python resolves annotations during registration, so register only trusted code.

## Embed a conversation

Use the same agent in place of `agent.run()`. The host assigns turn IDs, stores the session ID and sends back the revision and prompt token with each control.

```python
first = agent.chat({"id": "u1", "text": "stock"}, "session-1", 0)
answer = {
    "id": "u2",
    "reply_to": first["trace_id"],
    "edit": {"kind": "set", "values": {"query.sku": "0007"}},
}
result = agent.chat(answer, "session-1", first["revision"])
print(result["action"]["receipt"]["value"])  # 12
```

An identical retry returns the recorded response. A stale revision or a reused ID with different content raises `ValueError`. Sessions and results live in process memory. The host must control access, retention and session lifetime.

## Prototype an OpenAPI conversation

The [returns service](https://github.com/gojiplus/conversable/blob/main/examples/returns.yaml) describes order summaries, refunds and replacements. The [overlay](https://github.com/gojiplus/conversable/blob/main/examples/overlay.yaml) declares which operations change state, which fields depend on the order, and what requires confirmation. From a checkout, try the following.

```python
import json
from pathlib import Path
from conversable import Agent
from conversable.extract import returns

case = json.loads(Path("examples/returns.json").read_text())
context = case["public"] | case["world"]
agent = Agent.from_openapi(
    "examples/returns.yaml", "examples/overlay.yaml",
    context=context, interpreter=returns,
)
print(agent.compile_report())
messages = [
    {"id": "u1", "role": "user", "text": "Replace one chair from order 182371."},
    {"id": "u2", "role": "user", "text": "Desk chair. Actually refund it instead."},
    {"id": "u3", "role": "user", "text": "Make that two."},
]
print(agent.parse(messages, context)["drafts"][-1]["arguments"])
```

The final draft requests a refund for two units of line B on order 182371. Parsing cannot dispatch a call or grant confirmation. Without the supplied order snapshot, the desk chair remains unresolved. The example interpreter recognizes a small grammar.

## Extend the interface

An interpreter receives the message text, current draft and public operations. Return `None` to fall back to controls, or propose an edit such as `{"kind":"select","operation":"stock","values":{"query.sku":"0007"}}`. The runtime validates edits. See [interpreter examples](https://github.com/gojiplus/conversable/blob/main/src/conversable/extract.py).

The optional [LiteLLM adapter](https://github.com/gojiplus/conversable/blob/main/src/conversable/models.py) needs an explicit model, token price and budget. Install from a checkout with `uv sync --extra models`. It sends message text to the selected provider. Use only approved inputs. Budget screening is an estimate.

## Scope and evaluation

This early framework supports a scalar subset of service definitions and one active interactive operation. OpenAPI dispatch is mocked by default. Production HTTP execution, durable writes and general free-text understanding remain outside this build.

[Evaluate an interface](https://github.com/gojiplus/conversable/blob/main/EVALUATION.md) explains the separate benchmark, its mock gateway and [client examples](https://github.com/gojiplus/conversable/blob/main/reports/clients.md). Understudy is only needed for the simulation experiments. Run `uv sync --frozen` and `make ci` for core development.

The repository and Python import previously used `converse` and then `turntrial`. Use `conversable` for both.

Build the [documentation](https://gojiplus.github.io/conversable/) locally with `make docs`. Open `_site/index.html` to preview it.
