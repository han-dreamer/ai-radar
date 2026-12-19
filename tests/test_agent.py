import json
from dataclasses import replace
from datetime import timedelta

import httpx
import pytest

from radar.agent import plan_for, research, retrieve
from radar.domain import Item, today
from radar.trends import weekly


def item(i, title="AI Agent"):
    return Item("repo", f"https://github.com/lab/{i}", f"{title} {i}", "", today().isoformat(), 20)


def test_upsert_keeps_bookmark_and_metric(db):
    first = item(1)
    assert db.ingest([first, replace(first, url="", day="bad")]) == (1, 1)
    db.favorite(first.id, True)
    db.watch("AI Agent", True)
    assert db.ingest([replace(first, metric=66), item(2)]) == (1, 0)
    assert len(db.items()) == 2 and db.items(saved=True)[0]["metric"] == 66
    assert db.observe(first.id) == [{"day": today().isoformat(), "metric": 66}]
    assert len([r for r in db.items() if r["serial"] > db.watches()["AI Agent"]]) == 1


def test_match_and_scope(db):
    db.ingest([item(1, "Qwen"), item(2, "Llama"), item(3, "Agentic flow")])
    entries = db.items()
    assert len(retrieve(entries, plan_for("最近 Qwen 进展"))) == 1
    assert len(retrieve(entries, plan_for("总结近期技术热点"))) == 3
    assert len(retrieve(entries, plan_for("AI Agent有哪些开源项目？"))) == 1
    assert not retrieve(entries, plan_for("AI Agent相关论文"))
    assert not retrieve(entries, plan_for("量子芯片"))
    assert plan_for("模型训练").labels == ["模型训练"]


def test_agent_supplements_then_stops(db):
    calls = []

    def supplement(src, key):
        calls.append((src, key))
        db.ingest([item(i, "noveltool") for i in range(6)])
        return {"detail": "ok", "added": 6}

    report = list(research(db, "noveltool 开源项目", supplement=supplement))[-1]["result"]
    assert report["total"] == 6 and calls == [("repo", "noveltool")]
    assert "recheck" in [s["tool"] for s in report["trace"]]
    assert db.reports(report["id"])["total"] == 6
    list(research(db, "noveltool 开源项目", supplement=supplement))
    assert len(calls) == 1


def test_max_cost(db):
    calls = []

    def stub(src, key):
        calls.append(src)
        return {"detail": "no new data", "added": 0}

    r = list(research(db, "RAG", supplement=stub))[-1]["result"]
    assert calls == ["repo", "model"] and not r["evidence"]
    assert "无法判断" in r["summary"]


@pytest.mark.parametrize("citation", ["[1]", "[99]", "no reference"])
def test_model_tool_and_citations(db, monkeypatch, citation):
    monkeypatch.setenv("RADAR_LLM_URL", "https://model.invalid/v1/chat/completions")
    monkeypatch.setenv("RADAR_LLM_MODEL", "example")
    db.ingest([item(1)])

    def post(url, json, **kwargs):
        msg = {"content": "example " + citation}
        if "tools" in json:
            msg = {
                "tool_calls": [
                    {
                        "function": {
                            "name": "search_local",
                            "arguments": '{"sources":["repo"],"labels":["AI Agent"],"terms":[]}',
                        }
                    }
                ]
            }
        return httpx.Response(
            200, json={"choices": [{"message": msg}]}, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr("radar.agent.httpx.post", post)
    result = list(research(db, "智能体", model=True))[-1]["result"]
    assert result["plan"]["sources"] == ["repo"]
    assert bool(result["synthesis"]) == (citation == "[1]")


def test_model_failure_falls_back(db, monkeypatch):
    def fail(*a, **kw):
        raise TimeoutError("do-not-leak")

    monkeypatch.setattr("radar.agent.llm", fail)
    events = list(research(db, "AI Agent", model=True))
    assert events[0]["step"]["tool"] == "fallback"
    assert "do-not-leak" not in json.dumps(events)


def test_trends_skip_today_and_insufficient_windows():
    rows = []
    for i in range(15):
        for n in range(4):
            rows.append(
                {
                    "day": (today() - timedelta(days=i)).isoformat(),
                    "tags": ["多模态"] if i <= 7 or n == 1 else [],
                }
            )
    assert weekly(rows) == [dict(topic="多模态", current=28, size=28, before=7, previous=28, delta=75)]
    assert weekly(rows[:30]) == []
