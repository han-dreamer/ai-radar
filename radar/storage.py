"""Short SQLite transactions so readers remain responsive during network I/O."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from .domain import Item, now, repository, today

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


MIGRATION = """
CREATE TABLE IF NOT EXISTS run_items (
 seq INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs(id), item_id TEXT REFERENCES items(id),
 kind TEXT NOT NULL, observed TEXT NOT NULL, snapshot TEXT NOT NULL, UNIQUE(run_id,item_id)
);
CREATE INDEX IF NOT EXISTS discovery ON run_items(kind,item_id,seq);
CREATE TABLE IF NOT EXISTS repo_links (
 item_id TEXT PRIMARY KEY REFERENCES items(id), slug TEXT, original TEXT, basis TEXT
);
CREATE TABLE IF NOT EXISTS repo_cache (
 slug TEXT PRIMARY KEY, checked TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
 id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, title TEXT, plan TEXT, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS digests (
 subscription INTEGER, ending TEXT, body TEXT, PRIMARY KEY(subscription,ending)
);
"""


def snapshot(c, row, kind, run_id):
    obj = dict(row)
    obj["tags"] = json.loads(obj["tags"])
    obj.pop("saved", None)
    c.execute(
        """INSERT OR REPLACE INTO run_items(run_id,item_id,kind,observed,snapshot)
             VALUES(?,?,?,?,?)""",
        (run_id, obj["id"], kind, obj["last_seen"], json.dumps(obj, ensure_ascii=False)),
    )
    slug = repository(obj)
    if slug:
        paper = obj["source"] == "paper"
        c.execute(
            "INSERT OR REPLACE INTO repo_links VALUES(?,?,?,?)",
            (
                obj["id"],
                slug,
                obj["extra"] if paper else obj["url"],
                "Daily Papers" if paper else "GitHub",
            ),
        )
    else:
        c.execute("DELETE FROM repo_links WHERE item_id=?", (obj["id"],))


def upgrade(c, path):
    # SQLite's online backup API includes committed WAL pages. Never overwrite a previous backup.
    if c.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='items'").fetchone():
        backup = path.with_name(path.name + ".v1-" + now().replace(":", "-") + ".bak")
        if not backup.exists():
            target = sqlite3.connect(backup)
            try:
                c.backup(target)
                if target.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise RuntimeError("迁移前备份校验失败")
            finally:
                target.close()
    c.execute("BEGIN IMMEDIATE")
    if c.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    for statement in (SCHEMA + MIGRATION).split(";"):
        if statement.strip():
            c.execute(statement)
    for field in ("kind TEXT DEFAULT 'legacy'", "ended TEXT", "parser TEXT DEFAULT '1.0'"):
        c.execute("ALTER TABLE runs ADD COLUMN " + field)
    for row in c.execute("SELECT * FROM items"):
        snapshot(c, row, "legacy", None)
    c.execute("PRAGMA user_version=1")


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            upgrade(c, self.path)
            c.execute("""CREATE TABLE IF NOT EXISTS repo_checks (
                id INTEGER PRIMARY KEY,slug TEXT NOT NULL,checked TEXT NOT NULL,payload TEXT NOT NULL
            )""")

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def ingest(self, items, *, run_id=None, kind="routine", stamp=None):
        stamp = stamp or now()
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
                row = c.execute("SELECT * FROM items WHERE id=?", (item.id,)).fetchone()
                snapshot(c, row, kind, run_id)
                c.execute(
                    "INSERT OR REPLACE INTO observations VALUES (?,?,?)",
                    (item.id, stamp[:10], item.metric),
                )
        return added, rejected

    def items(self, days=30, *, saved=False, as_of=None, scope="all", run_ids=()):
        end = as_of or today()
        start = end - timedelta(days=days - 1)
        with self.db() as c:
            if saved or (scope == "all" and as_of is None):
                rows = c.execute(
                    "SELECT rowid AS serial,* FROM items WHERE saved=1 ORDER BY day DESC,id"
                    if saved
                    else "SELECT rowid AS serial,* FROM items WHERE day BETWEEN ? AND ? ORDER BY day DESC,id",
                    () if saved else (start.isoformat(), end.isoformat()),
                ).fetchall()
                result = [dict(row) for row in rows]
                for obj in result:
                    obj["tags"] = json.loads(obj["tags"])
            else:
                kinds = {
                    "all": ("routine", "legacy", "backfill", "research"),
                    "fixed": ("routine",),
                    "library": ("routine", "legacy", "backfill"),
                    "legacy": ("legacy",),
                    "backfill": ("backfill",),
                }[scope]
                where = "kind IN (" + ",".join("?" for _ in kinds) + ")"
                params = list(kinds)
                if run_ids:
                    where += " OR run_id IN (" + ",".join("?" for _ in run_ids) + ")"
                    params.extend(run_ids)
                rows = c.execute(
                    f"""SELECT s.snapshot,s.kind,i.saved,i.rowid AS serial
                    FROM run_items s JOIN items i ON s.item_id=i.id JOIN (
                      SELECT MAX(seq) AS latest FROM run_items WHERE ({where}) AND observed<? GROUP BY item_id
                    ) m ON m.latest=s.seq""",
                    (*params, (end + timedelta(days=1)).isoformat()),
                )
                result = []
                for row in rows:
                    obj = json.loads(row["snapshot"])
                    if start.isoformat() <= obj["day"] <= end.isoformat():
                        result.append(
                            dict(obj, saved=row["saved"], serial=row["serial"], origin=row["kind"])
                        )
                result.sort(key=lambda r: r["id"])
                result.sort(key=lambda r: r["day"], reverse=True)
        for obj in result:
            obj["score"] = Item(**{k: obj[k] for k in Item.__annotations__}).score(end)
            obj["repository"] = repository(obj)
        return result

    def begin(self, source, stamp, kind):
        with self.db() as c:
            return c.execute(
                """INSERT INTO runs(source,started,kind,parser,status,detail,fetched,added,rejected,elapsed)
                      VALUES(?,?,?,'1.1','running','采集中',0,0,0,0)""",
                (source, stamp, kind),
            ).lastrowid

    def finish(self, run_id, status, fetched, added, rejected, elapsed, detail):
        with self.db() as c:
            c.execute(
                """UPDATE runs SET ended=?,status=?,fetched=?,added=?,rejected=?,elapsed=?,detail=? WHERE id=?""",
                (now(), status, fetched, added, rejected, round(elapsed, 2), detail, run_id),
            )

    def origins(self, uid):
        with self.db() as c:
            return [
                dict(r)
                for r in c.execute(
                    """SELECT s.kind,s.observed,s.run_id,r.parser,r.status
                FROM run_items s LEFT JOIN runs r ON r.id=s.run_id WHERE s.item_id=? ORDER BY s.seq DESC LIMIT 50""",
                    (uid,),
                )
            ]

    def freshness(self):
        with self.db() as c:
            rows = c.execute("""SELECT source,max(coalesce(ended,started)) AS stamp FROM runs
                 WHERE status='ok' AND kind='routine' GROUP BY source""")
            return dict(rows)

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
