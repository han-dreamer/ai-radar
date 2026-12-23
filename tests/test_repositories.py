import base64

import httpx
import pytest

from radar.agent import plan_for
from radar.domain import Item, repo_slug, today
from radar.repositories import inspect_items


def rows(db):
    data = [
        Item(
            "paper",
            f"https://huggingface.co/papers/2412.0000{i}",
            "test",
            "",
            today().isoformat(),
            0,
            "https://github.com/eco/" + slug,
        )
        for i, slug in enumerate(["project", "project", "other"])
    ]
    db.ingest(data)
    return [x.id for x in data]


def test_repository_readme_and_cache(db, monkeypatch):
    ids = rows(db)
    monkeypatch.setattr("radar.repositories.time.sleep", lambda _: None)
    calls = []

    def reply(req):
        calls.append(req.url.path)
        if req.url.path.endswith("/readme"):
            return httpx.Response(
                200,
                json=dict(
                    encoding="base64",
                    html_url="https://github.com/eco/project/blob/dev/README.md",
                    content=base64.b64encode(
                        b"Intro\nuv sync\n8 GB GPU\n<script>alert(1)</script>"
                    ).decode(),
                ),
            )
        return httpx.Response(
            200,
            json=dict(
                private=False, full_name="eco/project", language="Python", archived=False, license=None
            ),
        )

    with httpx.Client(transport=httpx.MockTransport(reply)) as c:
        assert inspect_items(db, ids, client=c)[0]["state"] == "pending" and not calls
        a, b = inspect_items(db, ids[:2], online=True, client=c)
        assert a["signals"]["install"]["line"] == 2 and a["signals"]["hardware"]["line"] == 3
        assert b["cached"] and b["requests"] == 0 and len(calls) == 2
        assert inspect_items(db, [ids[0]], online=True, client=c)[0]["requests"] == 0
        assert inspect_items(db, ids, demo=True, client=c)[0]["state"] == "demo"
        with pytest.raises(ValueError):
            inspect_items(db, ids * 2, online=True, client=c)
        assert len(calls) == 2


def test_halt_on_limit(db):
    ids = rows(db)
    calls = []

    def reply(req):
        calls.append(req.url)
        return httpx.Response(403)

    with httpx.Client(transport=httpx.MockTransport(reply)) as c:
        results = inspect_items(db, ids, online=True, client=c)
        assert len(calls) == 1 and results[0]["limited"] and results[2]["state"] == "pending"
    assert not repo_slug("https://github.com/acme/..")
    assert not repo_slug("https://github.com.evil.example/acme/lib")


def test_end_to_end_prompt():
    p = plan_for("近 14 天有哪些多模态论文提供了代码？排除机器人方向，给我 3 个值得试跑的项目")
    assert p.limit == 3 and p.days == 14 and p.sources == ["paper"] and p.repo_link == "present"
    assert p.labels == ["多模态"] and p.exclude_topics == ["机器人"] and p.pending
