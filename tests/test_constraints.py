from datetime import date, timedelta

import pytest

from radar.agent import plan_for, research, retrieve
from radar.domain import Item

END = date(2024, 12, 19)


@pytest.fixture()
def papers(db, monkeypatch):
    monkeypatch.setattr("radar.storage.now", lambda: END.isoformat() + "T12:00:00+00:00")
    for i, title in enumerate(
        [
            "Multimodal tools",
            "Multimodal robot",
            "Multimodal agent",
            "Multimodal text",
            "Code generation",
            "Multimodal robot agent",
            "Agent",
        ]
    ):
        db.ingest(
            [
                Item(
                    "paper",
                    f"https://huggingface.co/papers/2612.0000{i}",
                    title,
                    "",
                    END.isoformat(),
                    i,
                    "" if i == 3 else f"https://github.com/lab/r{i}",
                )
            ]
        )
    db.ingest(
        [
            Item(
                "paper",
                "https://huggingface.co/papers/2612.00009",
                "Multimodal",
                "",
                (END - timedelta(days=9)).isoformat(),
            )
        ]
    )
    return db


@pytest.mark.parametrize(
    "question,ids",
    [
        ("有代码的多模态论文", [0, 1, 2, 5]),
        ("排除机器人的多模态论文", [0, 2, 3, 9]),
        ("同时涉及 AI Agent 和多模态的论文", [2, 5]),
        ("有代码的多模态论文，排除机器人方向", [0, 2]),
        ("没有代码的多模态论文", [3, 9]),
        ("多模态或 AI Agent 论文", [0, 1, 2, 3, 5, 6, 9]),
        ("代码生成论文", [4]),
        ("近7天未提供代码链接的多模态论文", [3]),
        ("多模态论文，排除多模态", []),
    ],
)
def test_hard_filters(papers, question, ids):
    result = list(research(papers, question, as_of=END))[-1]["result"]
    assert result["total"] == len(ids)
    assert sorted(int(r["url"][-1]) for r in result["evidence"]) == ids


def test_source_and_requirements():
    p = plan_for("最近一周有 GitHub 代码的多模态论文，显存不超过 8GB，给我3个项目")
    assert p.days == 7 and p.limit == 3 and p.repo_link == "present"
    assert p.sources == ["paper"] and p.pending and not p.terms


def test_edit_plan(papers):
    p = plan_for("多模态论文")
    p.exclude_topics = ["机器人"]
    p.repo_link = "present"
    assert len(retrieve(papers.items(14, as_of=END), p)) == 2
