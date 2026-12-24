# Agent API

Import `Agent` from `conversable`. Choose a constructor based on whether the
conversation should call a real function or simulate the operation.

```{eval-rst}
.. autoclass:: conversable.Agent
   :members: from_readers, from_functions, from_openapi, chat, run, compile_report
```

## Check a reader before starting a session

Use the compilation report to check how many readers are ready to call.
The report does not execute the reader.

```{doctest}
>>> from conversable import Agent
>>> def stock(sku: str) -> int:
...     return {"0007": 12}.get(sku, 0)
>>> agent = Agent.from_readers(
...     {"stock": stock},
...     authorize=lambda actor, operation, arguments: actor == "clerk",
...     context={"actor": "clerk"},
... )
>>> agent.compile_report()["live_ready"]
1
>>> first = agent.chat({"id": "u1", "text": "stock"}, "session-1", 0)
>>> answer = {
...     "id": "u2",
...     "reply_to": first["trace_id"],
...     "edit": {"kind": "set", "values": {"query.sku": "0007"}},
... }
>>> result = agent.chat(answer, "session-1", first["revision"])
>>> result["action"]["receipt"]["value"]
12
```
