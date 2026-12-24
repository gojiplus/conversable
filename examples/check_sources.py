"""Run selected client code with stub transports in a sibling checkout."""

from datetime import date
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from wikifuse.api import WikidataClient, WikipediaClient

from conversable.compiler import read

HERE = Path(__file__).parent
ROOT = HERE.resolve().parents[2]
REQUESTS = {
    item["op"]: item["values"] for pair in read(HERE / "requests.json") for item in pair
}


def test_tv_query(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "notnews/archive_news_cc/src"))
    from archive_news_cc.identifiers import build_query

    fields = REQUESTS["airDates"]
    start = date.fromisoformat(fields["start_date"])
    end = date.fromisoformat(fields["end_date"])
    assert build_query(start, end, contributor=fields["contributor"]) == (
        'collection:tvarchive AND date:[2024-08-01 TO 2024-08-07] AND contributor:"CNNW"'
    )
    with pytest.raises(ValueError):
        build_query(end, start)


def test_wiki():
    wiki = WikipediaClient()
    wiki.session = Mock()
    response = wiki.session.get.return_value
    response.json.return_value = {"query": {"search": [{"title": "Monsoon"}]}}
    assert wiki.search_articles(**REQUESTS["wikiSearch"]) == [{"title": "Monsoon"}]
    assert wiki.session.get.call_args.kwargs["params"]["srlimit"] == 4
    response.json.return_value = {"query": {"pages": {"42": {"extract": "Example"}}}}
    result = wiki.get_article_extract(**REQUESTS["wikiSummary"])
    assert result["page_id"] == 42 and result["language"] == "hi"
    assert wiki.session.get.call_args.kwargs["params"]["exsentences"] == 3
    assert wiki.session.get.call_args.args[0] == "https://hi.wikipedia.org/w/api.php"
    data = WikidataClient()
    data.session = Mock()
    data.session.get.return_value.json.return_value = {"entities": {"Q42": {}}}
    assert data.get_entity(**REQUESTS["entity"]).qid == "Q42"
    assert data.session.get.call_args.kwargs["params"]["languages"] == "en"


def test_doi_fallback(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "recite/softverse/paper"))
    from validate_bib import registered_title

    calls = []

    def fixture(request):
        calls.append(request.url.host)
        if len(calls) == 1:
            return httpx.Response(404)
        return httpx.Response(
            200, json={"data": {"attributes": {"titles": [{"title": "Example"}]}}}
        )

    with httpx.Client(transport=httpx.MockTransport(fixture)) as client:
        assert registered_title(client, **REQUESTS["registeredTitle"]) == "Example"
    assert calls == ["api.crossref.org", "api.datacite.org"]
