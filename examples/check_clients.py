"""Run from this checkout with the sibling repositories present."""

import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

from clients import catalog, local, rows


def check():
    root = Path(__file__).resolve().parents[2]
    for repo in ["data-tally", "package-tally"]:
        sys.path.insert(0, str(root / repo / "src"))
    from data_tally import core as data
    from package_tally import core as packages

    for service, _, op, key, _, value, *_ in rows[:5]:
        _, args = local(f"{op} {key}={value}", catalog)
        bodies = {
            "dataverse": {"downloadCount": 7},
            "zenodo": {"conceptrecid": value, "stats": {"downloads": 7}},
            "huggingface": {"id": value, "downloadsAllTime": 7},
            "cran": [
                {
                    "package": value,
                    "start": "2012-10-01",
                    "end": "2025-01-01",
                    "downloads": 7,
                }
            ],
        }

        class Fixture:
            def fetch(self, url):
                if url.endswith("/last-day"):
                    body = '[{"start":"2025-01-01","end":"2025-01-01"}]'
                elif service == "pepy":
                    body = (
                        '<svg xmlns="http://www.w3.org/2000/svg">'
                        "<text>downloads</text><text>7</text></svg>"
                    )
                else:
                    body = json.dumps(bodies[service])
                assert value in unquote(url) or url.endswith("/last-day")
                return dict(body=body, fetched_at="fixture", sha256="fixture")

        if key == "id":
            record = data.collect([data.Dataset(service, **args)], Fixture())[
                "datasets"
            ][0]
        else:
            ecosystem = "pypi" if service == "pepy" else "cran"
            record = packages.collect([packages.Package(ecosystem, **args)], Fixture())[
                "packages"
            ][0]
        assert record["downloads"] == 7, record
        print(service, record["url"], record["downloads"])


if __name__ == "__main__":
    with patch("socket.socket", side_effect=AssertionError("offline")):
        check()
