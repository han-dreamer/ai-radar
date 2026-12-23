import sqlite3
from dataclasses import replace

from radar.domain import Item, now, today
from radar.storage import SCHEMA, Store


def test_upgrade(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(SCHEMA)
    old.execute(
        "INSERT INTO items VALUES('A','repo','https://github.com/aa/b','abc','',?,0,'','[]',?,?,1)",
        (today().isoformat(), now(), now()),
    )
    old.commit()
    old.close()
    s = Store(path)
    s = Store(path)
    assert not s.items(scope="fixed")
    assert len(s.items(scope="legacy")) == len(s.items(saved=True)) == 1
    assert len(list(tmp_path.glob("*.bak"))) == 1
    assert s.origins("A")[0]["kind"] == "legacy"


def test_snapshot_isolation(db):
    row = Item("repo", "https://github.com/demo/repo", "RAG", "", today().isoformat())
    db.ingest([row])
    fixed = db.items(scope="fixed")
    uid = db.begin("repo", now(), "research")
    db.ingest(
        [replace(row, title="Agent", metric=400), replace(row, url="https://github.com/demo/new")],
        run_id=uid,
        kind="research",
    )
    assert db.items(scope="fixed") == fixed == db.items(scope="library")
    extended = db.items(scope="library", run_ids=[uid])
    assert len(extended) == 2 and any("AI Agent" in r["tags"] for r in extended)
    assert len(db.origins(row.id)) == 2
    db.ingest([replace(row, title="Agent")], kind="backfill")
    assert db.items(scope="fixed") == fixed and len(db.items(scope="backfill")) == 1


def test_supplement_cannot_shift_fixed_ranking(db):
    from datetime import date, timedelta

    from radar.trends import weekly

    end = date(2024, 12, 31)
    stamp = end.isoformat()
    db.ingest(
        [
            Item(
                "repo",
                f"https://github.com/test/r{i}",
                "Agent" if i < 28 else "RAG",
                "",
                (end - timedelta(days=i // 4 + 1)).isoformat(),
            )
            for i in range(56)
        ],
        stamp=stamp,
    )
    before = weekly(db.items(scope="fixed", as_of=end), end)
    assert before and before[0]["topic"] == "AI Agent"
    uid = db.begin("repo", stamp, "research")
    db.ingest(
        [
            Item(
                "repo",
                f"https://github.com/test/add{i}",
                "RAG",
                "",
                (end - timedelta(days=1)).isoformat(),
            )
            for i in range(30)
        ],
        stamp=stamp,
        kind="research",
        run_id=uid,
    )
    assert before == weekly(db.items(scope="fixed", as_of=end), end)
    extended = db.items(scope="library", run_ids=[uid], as_of=end)
    assert len(extended) == 86 and weekly(extended, end) != before
