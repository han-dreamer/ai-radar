import json
from datetime import date, timedelta

from radar.digests import digest, subscribe, subscriptions
from radar.domain import Item
from radar.query import parse


def test_calendar_week_and_freeze(db):
    anchor = date(2024, 12, 16)
    row = Item("repo", "https://github.com/r/example", "Multimodal", "", "2024-12-12", 10)
    for d, v in [(12, 10), (12, 30), (13, 30), (14, 46)]:
        db.ingest(
            [Item(row.source, row.url, row.title, "", row.day, v)], stamp=f"2024-12-{d}T12:00:00+00:00"
        )
    db.ingest(
        [Item("repo", "https://github.com/r/hide", "Multimodal", "", row.day)],
        kind="research",
        stamp="2024-12-13",
    )
    db.ingest(
        [Item("paper", "https://huggingface.co/papers/2412.11111", "Multimodal", "", row.day)],
        stamp="2024-12-13",
    )
    with db.db() as c:
        c.execute(
            "INSERT INTO repo_checks(slug,checked,payload) VALUES(?,?,?)",
            ("r/example", "2024-12-13", json.dumps(dict(signals={"weights": 1}, state="accessible"))),
        )
    db.ingest(
        [Item("repo", "https://github.com/r/late", "Multimodal", "", row.day)], stamp="2024-12-16"
    )
    db.ingest([Item("repo", row.url, "Retitled later", "", row.day, 500)], stamp="2024-12-16")
    plan = parse("多模态")
    uid = subscribe(db, "例", plan)
    assert uid == subscribe(db, "重复", plan)
    out = digest(db, uid, as_of=anchor)
    assert out["discovered"] == 2
    assert out["total"] == 2 and len(out["changes"]) == 1 and out["changes"][0]["delta"] == 16
    assert out["updates"][0]["keys"] == ["accessible", "weights"]
    assert out["groups"][0]["previous"]["days"] == 0
    db.ingest([Item("repo", "https://github.com/r/Z", "Multimodal", "", row.day)], stamp="2024-12-14")
    assert digest(db, uid, as_of=anchor) == out
    other = digest(db, uid, as_of=anchor + timedelta(days=7))
    assert not other["updates"] and not other["changes"] and other["total"] == 0
    assert len(subscriptions(db)[0]["dates"]) == 2
    old = db.items(scope="all", as_of=anchor - timedelta(days=1))
    assert next(i["metric"] for i in old if i["id"] == row.id) == 46
    assert not any(i["url"].endswith("/late") for i in old)


def test_pause_and_scheduled_publication(db, monkeypatch):
    from radar.digests import publish_due

    end = date(2024, 12, 23)
    monkeypatch.setattr("radar.digests.today", lambda: end)
    uid = subscribe(db, "专题", parse("多模态"))
    for source, day, kind in [
        ("repo", 12, "routine"),
        ("model", 18, "routine"),
        ("model", 19, "backfill"),
        ("paper", 20, "research"),
    ]:
        host = {"repo": "github.com", "model": "huggingface.co", "paper": "huggingface.co"}[source]
        stamp = f"2024-12-{day}"
        db.ingest(
            [Item(source, f"https://{host}/demo/{day}", "Multimodal", "", stamp)],
            stamp=stamp,
            kind=kind,
        )
    with db.db() as c:
        c.execute("UPDATE subscriptions SET active=0")
    publish_due(db)
    assert digest(db, uid) is None
    assert not subscriptions(db)[0]["dates"]
    assert subscribe(db, "重新启用", parse("多模态")) == uid
    publish_due(db)
    publish_due(db)
    assert subscriptions(db)[0]["dates"] == ["2024-12-22"]
    out = digest(db, uid)
    windows = {g["source"]: g for g in out["groups"]}
    assert windows["repo"]["previous"]["matched"] == 1
    assert windows["repo"]["current"]["size"] == 0
    assert out["total"] == out["discovered"] == 1
    assert not out["changes"]
