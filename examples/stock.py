"""Run an interactive lookup using only local data."""

from conversable import Agent


def stock(sku: str, *, warehouse: str = "west") -> int:
    return {("west", "0007"): 12, ("west", "0008"): 0}.get((warehouse, sku), 0)


def allowed(actor, operation, arguments):
    return (
        actor == "clerk" and operation == "stock" and arguments["warehouse"] == "west"
    )


def main():
    agent = Agent.from_readers(
        {"stock": stock},
        authorize=allowed,
        context={"actor": "clerk"},
        overlay={
            "version": "0.1",
            "operations": {
                "stock": {"fields": {"query.sku": {"label": "Which product code?"}}}
            },
        },
    )
    agent.run()


if __name__ == "__main__":
    main()
