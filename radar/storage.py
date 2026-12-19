"""Short SQLite transactions so readers remain responsive during network I/O."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from .domain import Item, now, today

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
 id TEXT PRIMARY KEY, source TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL, summary TEXT NOT NULL, day TEXT NOT NULL, metric INTEGER NOT NULL,
 extra TEXT NOT NULL, tags TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
 saved INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS event_day ON items(day DESC, source);
CREATE TABLE IF NOT EXISTS observations (
 item TEXT REFERENCES items(id), day TEXT, metric INTEGER, PRIMARY KEY(item, day)
);
CREATE TABLE IF NOT EXISTS runs (
 id INTEGER PRIMARY KEY, source TEXT, started TEXT, status TEXT, fetched INTEGER,
 added INTEGER, rejected INTEGER, elapsed REAL, detail TEXT
);
CREATE TABLE IF NOT EXISTS reports (
 id INTEGER PRIMARY KEY, created TEXT, question TEXT, payload TEXT
);
CREATE TABLE IF NOT EXISTS watches (topic TEXT PRIMARY KEY, seen INTEGER NOT NULL);
"""


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def ingest(self, items):
        stamp = now()
        added = rejected = 0
        with self.db() as c:
            for item in items:
                if not item.valid():
                    rejected += 1
                    continue
                cur = c.execute(
                    """INSERT OR IGNORE INTO items
                    (id,source,url,title,summary,day,metric,extra,tags,first_seen,last_seen)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        item.id,
                        item.source,
                        item.url,
                        item.title,
                        item.summary,
                        item.day,
                        item.metric,
                        item.extra,
                        json.dumps(item.tags, ensure_ascii=False),
                        stamp,
                        stamp,
                    ),
                )
                if cur.rowcount:
                    added += 1
                else:
                    c.execute(
                        """UPDATE items SET title=?,summary=?,day=?,metric=?,extra=?,tags=?,last_seen=?
                        WHERE id=?""",
                        (
                            item.title,
                            item.summary,
                            item.day,
                            item.metric,
                            item.extra,
                            json.dumps(item.tags, ensure_ascii=False),
                            stamp,
                            item.id,
                        ),
                    )
                c.execute(
                    "INSERT OR REPLACE INTO observations VALUES (?,?,?)",
                    (item.id, stamp[:10], item.metric),
                )
        return added, rejected

    def items(self, days=30, *, saved=False):
        end = today()
        start = end - timedelta(days=days - 1)
        with self.db() as c:
            rows = c.execute(
                "SELECT rowid AS serial,* FROM items WHERE saved=1 ORDER BY day DESC,id"
                if saved
                else "SELECT rowid AS serial,* FROM items WHERE day BETWEEN ? AND ? ORDER BY day DESC,id",
                () if saved else (start.isoformat(), end.isoformat()),
            ).fetchall()
        data = []
        for row in rows:
            obj = dict(row)
            obj["tags"] = json.loads(obj["tags"])
            obj["score"] = Item(**{k: obj[k] for k in Item.__annotations__}).score(end)
            data.append(obj)
        return data

    def watches(self):
        with self.db() as c:
            return dict(c.execute("SELECT topic, seen FROM watches"))

    def watch(self, tag, enabled):
        with self.db() as c:
            if enabled:
                c.execute(
                    "INSERT OR REPLACE INTO watches SELECT ?,coalesce(max(rowid),0) FROM items", (tag,)
                )
            else:
                c.execute("DELETE FROM watches WHERE topic=?", (tag,))

    def favorite(self, uid, value):
        with self.db() as c:
            return c.execute("UPDATE items SET saved=? WHERE id=?", (int(value), uid)).rowcount

    def observe(self, uid):
        with self.db() as c:
            return [
                dict(x)
                for x in c.execute(
                    "SELECT day,metric FROM observations WHERE item=? ORDER BY day", (uid,)
                )
            ]

    def log(self, source, started, status, fetched, added, rejected, elapsed, detail):
        with self.db() as c:
            c.execute(
                """INSERT INTO runs(source,started,status,fetched,added,rejected,elapsed,detail)
                         VALUES(?,?,?,?,?,?,?,?)""",
                (source, started, status, fetched, added, rejected, round(elapsed, 2), detail),
            )

    def runs(self, limit=64):
        with self.db() as c:
            return [dict(x) for x in c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))]

    def report(self, payload):
        with self.db() as c:
            return c.execute(
                "INSERT INTO reports(created,question,payload) VALUES(?,?,?)",
                (now(), payload["question"], json.dumps(payload, ensure_ascii=False)),
            ).lastrowid

    def reports(self, uid=None):
        with self.db() as c:
            if uid is not None:
                row = c.execute("SELECT payload FROM reports WHERE id=?", (uid,)).fetchone()
                return json.loads(row[0]) if row else None
            return [
                dict(x)
                for x in c.execute("SELECT id,question,created FROM reports ORDER BY id DESC LIMIT 50")
            ]
