"""Independent structured adapter. The host supplies only a public catalog and gateway."""

import re


class DirectMenu:
    starts_with_menu = True

    def __init__(self, gateway, catalog):
        self.gateway = gateway
        self.catalog = catalog
        self.name = None

    def reset(self, public):
        self.name = None

    def start(self):
        return dict(kind="menu", choices={k: k for k in self.catalog}, token="menu")

    def step(self, turn):
        if self.name is None:
            self.name = turn["edit"]["id"]
            self.field = "query." + next(iter(self.catalog[self.name]["fields"]))
            return dict(kind="ask", field=self.field, token="field")
        values = turn["edit"]["values"]
        schema = next(iter(self.catalog[self.name]["fields"].values()))
        if set(values) != {self.field} or not re.fullmatch(
            schema["pattern"], values[self.field]
        ):
            return dict(kind="ask", field=self.field, token="repair")
        receipt = self.gateway.execute(
            dict(operation=self.name, arguments=values, write=False, confirmed=False),
            "lookup",
        )
        return dict(kind="result", receipt=receipt)
