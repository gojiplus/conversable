"""Opt-in structured extraction. No provider selection or automatic retries."""

import json

from .compiler import canonical, digest, require, valid


class LiteLLM:
    def __init__(
        self, model, *, timeout=5, max_tokens=128, budget_usd=0, price_per_token=None
    ):
        self.model = model
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.budget = budget_usd
        self.rate = price_per_token
        self.records = []

    def __call__(self, text, draft, ops):
        require(
            self.budget > 0 and self.rate and self.rate > 0, "missing price or budget"
        )
        import litellm

        provider, model = self.model.split("/", 1)
        require(
            litellm.supports_response_schema(model=model, custom_llm_provider=provider),
            "schema support required",
        )
        allowed = {
            k: [key for key, f in op["fields"].items() if not f.get("sensitive")]
            for k, op in ops.items()
        }
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["operation", "arguments"],
            "properties": {
                "operation": {"type": "string", "enum": [""] + list(allowed)},
                "arguments": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["key", "value"],
                        "properties": {
                            "key": {"type": "string"},
                            "value": {"type": "string"},
                        },
                    },
                },
            },
        }
        messages = [
            {
                "role": "system",
                "content": "Extract one affirmative request, else empty operation. "
                "Copy literal values only. Fields " + canonical(allowed),
            },
            {"role": "user", "content": text},
        ]
        prompt_tokens = litellm.token_counter(model=self.model, messages=messages)
        require(
            (prompt_tokens + len(canonical(schema).encode()) + self.max_tokens)
            * self.rate
            <= self.budget,
            "estimated turn budget exceeded",
        )
        record = dict(
            model=self.model,
            prompt=digest(messages[0]),
            tokens=None,
            cost=None,
            retries=0,
            status="failed",
        )
        self.records.append(record)
        response = litellm.completion(
            model=self.model,
            messages=messages,
            timeout=self.timeout,
            max_tokens=self.max_tokens,
            num_retries=0,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "proposal", "schema": schema, "strict": True},
            },
        )
        record.update(
            resolved=response.model,
            tokens=response.usage.total_tokens,
            cost=response.usage.total_tokens * self.rate,
        )
        parsed = json.loads(response.choices[0].message.content)
        require(valid(schema, parsed), "malformed proposal")
        name = parsed["operation"]
        values = {}
        for pair in parsed["arguments"]:
            key, value = pair["key"], pair["value"]
            require(
                name and key in allowed[name] and key not in values and value in text,
                "unsupported argument",
            )
            values[key] = value
        record["status"] = "ok"
        if name:
            return dict(kind="select", operation=name, values=values)
