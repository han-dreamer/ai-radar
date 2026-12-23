"""Local weekly digests, frozen per subscription and completed UTC calendar week."""

import json
from collections import defaultdict
from datetime import timedelta

from .domain import SOURCES, now, today
from .query import Plan, retrieve


def subscribe(store, title, plan):
    # Each immutable plan is a subscription version. Re-enabling reuses archived reports.
    payload = plan.model_dump_json()
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT id FROM subscriptions WHERE plan=?", (payload,)).fetchone()
        if row:
            c.execute("UPDATE subscriptions SET active=1 WHERE id=?", (row[0],))
            return row[0]
        return c.execute(
            "INSERT INTO subscriptions(created,title,plan) VALUES(?,?,?)", (now(), title, payload)
        ).lastrowid


def subscriptions(store):
    with store.db() as c:
        records = []
        for r in c.execute("SELECT * FROM subscriptions ORDER BY active DESC,id DESC"):
            dates = [
                x[0]
                for x in c.execute(
                    "SELECT ending FROM digests WHERE subscription=? ORDER BY ending DESC", (r["id"],)
                )
            ]
            records.append({**dict(r), "plan": json.loads(r["plan"]), "dates": dates})
        return records


def last_sunday(as_of):
    return as_of - timedelta(days=as_of.weekday() + 1)


def changes(store, candidates, start, stop):
    lookup = {r["id"]: r for r in candidates}
    slugs = {r["repository"] for r in candidates if r["repository"]}
    stamps = defaultdict(dict)
    notices = []
    with store.db() as c:
        first = c.execute(
            """SELECT item_id, MIN(observed) AS first_routine FROM run_items
            WHERE kind='routine' GROUP BY item_id HAVING first_routine>=? AND first_routine<?""",
            (start, stop),
        )
        discovered = sum(row["item_id"] in lookup for row in first)
        for row in c.execute(
            """SELECT item_id,observed,snapshot FROM run_items
          WHERE kind='routine' AND observed>=? AND observed<? ORDER BY seq""",
            (start, stop),
        ):
            uid = row["item_id"]
            if uid in lookup and lookup[uid]["source"] != "news":
                stamps[uid][row["observed"][:10]] = json.loads(row["snapshot"])["metric"]
        seen = defaultdict(set)
        for row in c.execute("SELECT * FROM repo_checks WHERE checked<? ORDER BY id", (stop,)):
            slug = row["slug"]
            if slug not in slugs:
                continue
            doc = json.loads(row["payload"])
            keys = set(doc["signals"])
            if doc["state"] == "accessible":
                keys.add("accessible")
            diff = keys - seen[slug]
            if diff and row["checked"] >= start:
                notices.append({"slug": slug, "checked": row["checked"], "keys": sorted(diff)})
            seen[slug].update(keys)
    metrics = []
    for uid, obs in stamps.items():
        if len(obs) < 2:
            continue
        a, b = min(obs), max(obs)
        metrics.append(
            dict(
                id=uid,
                source=lookup[uid]["source"],
                title=lookup[uid]["title"],
                first=a,
                last=b,
                before=obs[a],
                after=obs[b],
                delta=obs[b] - obs[a],
            )
        )
    return sorted(metrics, key=lambda x: -abs(x["delta"])), notices, discovered


def digest(store, uid, *, ending=None, as_of=None):
    current = as_of or today()
    last = last_sunday(current)
    end = (ending or last).isoformat()
    with store.db() as c:
        saved = c.execute(
            "SELECT body FROM digests WHERE subscription=? AND ending=?", (uid, end)
        ).fetchone()
        if saved:
            return json.loads(saved[0])
        row = c.execute("SELECT * FROM subscriptions WHERE id=? AND active=1", (uid,)).fetchone()
    if not row or end != last.isoformat():
        return None
    plan = Plan.model_validate_json(row["plan"])
    start = (last - timedelta(days=6)).isoformat()
    prev = (last - timedelta(days=13)).isoformat()
    stop = (last + timedelta(days=1)).isoformat()
    items = store.items(30, as_of=last, scope="fixed")
    selected = retrieve(items, plan)
    matched = {r["id"] for r in selected}
    recent = [r for r in selected if start <= r["day"] < stop]
    groups = []
    for src in plan.sources or SOURCES:
        windows = []
        for a, b in [(prev, start), (start, stop)]:
            group = [r for r in items if a <= r["day"] < b and r["source"] == src]
            windows.append(
                dict(
                    size=len(group),
                    matched=sum(r["id"] in matched for r in group),
                    days=len({r["day"] for r in group}),
                )
            )
        groups.append(dict(source=src, previous=windows[0], current=windows[1]))
    metrics, notices, discovered = changes(store, selected, start, stop)
    result = dict(
        subscription=uid,
        title=row["title"],
        start=start,
        end=end,
        generated=now(),
        plan=plan.model_dump(),
        groups=groups,
        total=len(recent),
        discovered=discovered,
        evidence=recent[: plan.limit],
        changes=metrics,
        updates=notices,
    )
    with store.db() as c:
        c.execute(
            "INSERT OR IGNORE INTO digests VALUES(?,?,?)",
            (uid, end, json.dumps(result, ensure_ascii=False)),
        )
        return json.loads(
            c.execute(
                "SELECT body FROM digests WHERE subscription=? AND ending=?", (uid, end)
            ).fetchone()[0]
        )


def publish_due(store):
    for sub in subscriptions(store):
        if sub["active"] and last_sunday(today()).isoformat() not in sub["dates"]:
            digest(store, sub["id"])
