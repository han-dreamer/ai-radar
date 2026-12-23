from collections import Counter

from radar.evaluate import evaluate, load, records, window
from radar.query import Plan, accepts, retrieve


def test_annotations():
    cases = load("questions")
    items = records()
    ids = {r["id"] for r in items}
    assert len(items) == len(ids) == 25
    assert len({q["question"] for q in cases}) == len(cases) == 30
    assert set(load("baseline")) == {c["question"] for c in cases}
    assert sorted(Counter((q["split"], q["group"]) for q in cases).values()) == [2] * 5 + [4] * 5
    for q in cases:
        assert (not q["expected"]) == (q["group"] == "empty")
        truth = Plan(**q["plan"])
        assert set(q["expected"]) <= {r["id"] for r in window(items, truth.days) if accepts(r, truth)}
        assert set(load("baseline")[q["question"]]) <= ids


def test_comparison():
    run = evaluate()
    assert run["plan_exact"] == 30
    assert run["baseline"]["exact"] == 14
    assert run["substring"]["exact"] == 29
    assert run["structured"]["errors"] == []
    assert run["structured"]["violations"] == 0
    assert run["structured"]["hits"] == 50 and run["structured"]["slots"] == 120
    assert run["structured"]["empty_questions"] == 6
    assert evaluate("holdout")["questions"] == 10
    if run["fts5"]:
        assert run["fts5"]["violations"] == 0 and run["fts5"]["exact"] == 30


def test_entity_matches_word_and_version_but_not_unrelated_name():
    rows = [
        dict(title=name, summary="", extra="", tags=[], day="2024-01-01", score=1)
        for name in ["Ollama", "LlamaFactory", "Llama3.2", "中文Llama模型", "lab/LLAMA-v3"]
    ]
    assert retrieve(rows, Plan(terms=["llama"])) == rows[2:]
    assert retrieve(rows, Plan(terms=["中文"])) == [rows[3]]
    assert retrieve(rows, Plan(terms=["3.2"])) == [rows[2]]
