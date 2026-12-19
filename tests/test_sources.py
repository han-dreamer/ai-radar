import json
from datetime import timedelta
from html import escape

import httpx
import pytest
from defusedxml.common import EntitiesForbidden

from radar.domain import Item, today
from radar.sources import DAILY, HF, collect, parse_models, parse_news, parse_papers, parse_repos


def paper_page(day, pid="2412.12345"):
    obj = dict(
        dateString=day.isoformat(),
        prevDate=(day - timedelta(days=1)).isoformat(),
        dailyPapers=[dict(paper=dict(id=pid, upvotes=41), summary="A paper on retrieval")],
    )
    return f"""<main data-target="DailyPapers" data-props="{escape(json.dumps(obj))}">
        <article><h3><a href="/papers/{pid}"> A new <em>method</em> </a></h3></article></main>"""


def test_html_card():
    rows, day, prev = parse_papers(paper_page(today()))
    assert day == today() and prev == day - timedelta(days=1)
    assert rows[0].title == "A new method" and rows[0].metric == 41
    assert rows[0].tags == ["RAG 检索"]


def test_html_pagination_and_partial_failure(db, monkeypatch):
    monkeypatch.setattr("radar.sources.time.sleep", lambda _: None)
    paths = []

    def reply(req):
        paths.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if str(req.url) == DAILY:
            return httpx.Response(302, headers={"location": "/papers/date/" + today().isoformat()})
        if paths[-1].endswith(today().isoformat()):
            return httpx.Response(200, text=paper_page(today()))
        return httpx.Response(200, text="<h1>Changed!</h1>")

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        result = collect(db, "paper", pages=2, client=client)
    assert paths == [
        HF + "/robots.txt",
        DAILY,
        DAILY + "/date/" + today().isoformat(),
        DAILY + "/date/" + (today() - timedelta(days=1)).isoformat(),
    ]
    assert result["status"] == "partial" and len(db.items()) == 1


def test_robots_denial(db):
    def reply(req):
        assert req.url.path == "/robots.txt"
        return httpx.Response(200, text="User-agent: *\nDisallow: /papers")

    with httpx.Client(transport=httpx.MockTransport(reply)) as c:
        assert "robots" in collect(db, "paper", client=c)["detail"]


def test_rss_and_utc():
    rss = b"<rss><channel><item><title>Hello</title><link>https://openai.com/article/?src=a</link><pubDate>Wed, 10 Jan 2024 02:00:00 +0800</pubDate></item></channel></rss>"
    row = parse_news(rss)[0]
    assert row.day == "2024-01-09" and row.url == "https://openai.com/article/" and row.valid()
    with pytest.raises(EntitiesForbidden):
        parse_news(b'<!DOCTYPE x [<!ENTITY t "blocked">]><rss>&t;</rss>')


def test_json():
    model = parse_models(
        [{"id": "lab/m", "likes": 9, "createdAt": "2024-01-02", "tags": ["license:mit"]}]
    )[0]
    repo = parse_repos(
        {
            "items": [
                {
                    "html_url": "https://github.com/org/lib",
                    "full_name": "org/lib",
                    "license": None,
                    "created_at": "2024-01-02T00:00:00Z",
                    "language": "Python",
                }
            ]
        }
    )[0]
    assert repo.valid() and repo.extra == "Python"
    assert model.valid() and model.metric == 9 and "license:mit" in model.summary


def test_retries_and_secrets(db, monkeypatch):
    monkeypatch.setenv("RADAR_GITHUB_TOKEN", "fake-only")
    monkeypatch.setattr("radar.sources.time.sleep", lambda _: None)
    calls = []

    def reply(req):
        calls.append(req)
        return httpx.Response(503 if len(calls) == 1 else 429, text="fake-only")

    with httpx.Client(transport=httpx.MockTransport(reply)) as c:
        assert collect(db, "repo", client=c)["status"] == "error"
        collect(db, "model", client=c)
    assert len(calls) == 3 and "authorization" in calls[0].headers
    assert "authorization" not in calls[-1].headers and "fake-only" not in str(db.runs())


@pytest.mark.parametrize(
    "url", ["javascript:foo", "https://github.com@host.io/1", "https://host.io/", "https://github.com/"]
)
def test_invalid_links(url):
    assert not Item("repo", url, "test", "", today().isoformat()).valid()
