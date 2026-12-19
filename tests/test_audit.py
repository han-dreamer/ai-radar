from radar.audit import compare, measure
from radar.demo import seed


def test_probe_does_not_write_to_live_history(db):
    seed(db)
    rows = db.items()
    metrics = measure(rows)
    assert metrics["total"] == metrics["distinct_urls"] == len(rows)
    assert sum(g["count"] for g in metrics["sources"].values()) == len(rows)
    result = compare(rows, "多模态论文")
    assert result["local"]["evidence_sources"] == ["paper"]
    assert not db.reports()
