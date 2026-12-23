"""Reproducible offline retrieval comparison. The synthetic labels are independent of parsing."""

import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

from .agent import choose
from .domain import HOSTS, Item
from .query import Plan, accepts, parse, retrieve

FIXTURES = Path(__file__).resolve().parent.parent / "benchmark"
END = date(2024, 12, 31)


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf8"))


def records():
    items = []
    for doc in load("records"):
        src = doc["source"]
        day = END - timedelta(days=doc["age"])
        item = Item(
            src,
            f"https://{HOSTS[src]}/example/{doc['id']}",
            doc["title"],
            "",
            day.isoformat(),
            doc["metric"],
            doc["extra"],
        )
        items.append(dict(asdict(item), id=doc["id"], tags=item.tags, score=item.score(END)))
    return items


def index(db, items):
    try:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(uid UNINDEXED, title, summary, extra)")
    except sqlite3.OperationalError as error:
        if "no such module" in str(error):
            return False
        raise
    db.executemany("INSERT INTO docs VALUES(:id,:title,:summary,:extra)", items)
    return True


def window(items, days):
    since = (END - timedelta(days=days - 1)).isoformat()
    return [r for r in items if since <= r["day"] <= END.isoformat()]


def search(db, items, plan, mode):
    subset = window(items, plan.days)
    if mode == "fts5" and plan.terms:
        expression = " OR ".join('"' + t.replace('"', '""') + '"' for t in plan.terms)
        valid = {r["id"]: r for r in subset if accepts(r, plan)}
        hits = db.execute(
            "SELECT uid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs,0,2,1,1),uid", (expression,)
        )
        ranked = [valid[key] for (key,) in hits if key in valid]
    else:
        ranked = retrieve(subset, plan, boundaries=mode != "substring")
    return choose(ranked, min(plan.limit, 5))


def compare(db, items, cases, mode):
    archived = load("baseline") if mode == "baseline" else None
    lookup = {r["id"]: r for r in items}
    wrong = []
    count = conflicts = hits = expected = empty = false_positive = 0
    start = perf_counter()
    for case in cases:
        question = case["question"]
        gold = set(case["expected"])
        if archived is not None:
            result = [lookup[uid] for uid in archived[question]]
        else:
            result = search(db, items, parse(question), mode)
        got = {r["id"] for r in result}
        count += len(result)
        truth = Plan(**case["plan"])
        allowed = {r["id"] for r in window(items, truth.days) if accepts(r, truth)}
        conflicts += len(got - allowed)
        hits += len(got & gold)
        expected += len(gold)
        if not gold:
            empty += 1
            false_positive += bool(got)
        if gold != got:
            wrong.append(
                dict(question=question, missing=sorted(gold - got), unexpected=sorted(got - gold))
            )
    ms = (perf_counter() - start) * 1000
    slots = 5 * (len(cases) - empty)
    return dict(
        exact=len(cases) - len(wrong),
        returned=count,
        violations=conflicts,
        violation_rate=round(conflicts / count, 4) if count else None,
        hits=hits,
        relevant=expected,
        recall=round(hits / expected, 4) if expected else None,
        slots=slots,
        precision_at_5=round(hits / slots, 4) if slots else None,
        empty_questions=empty,
        false_positives_on_empty=false_positive,
        ms=round(ms, 3) if archived is None else None,
        errors=wrong,
    )


def evaluate(split="all"):
    cases = [c for c in load("questions") if split == "all" or c["split"] == split]
    items = records()
    errors = []
    for c in cases:
        gold = Plan(**c["plan"]).model_dump()
        actual = parse(c["question"]).model_dump()
        diff = {k: [v, actual[k]] for k, v in gold.items() if v != actual[k]}
        if diff:
            errors.append(dict(question=c["question"], fields=diff))
    with closing(sqlite3.connect(":memory:")) as db:
        then = perf_counter()
        available = index(db, items)
        build = round((perf_counter() - then) * 1000, 3)
        return dict(
            split=split,
            questions=len(cases),
            records=len(items),
            network_calls=0,
            model_calls=0,
            plan_exact=len(cases) - len(errors),
            plan_errors=errors,
            baseline=compare(db, items, cases, "baseline"),
            substring=compare(db, items, cases, "substring"),
            structured=compare(db, items, cases, "structured"),
            index_ms=build if available else None,
            fts5=compare(db, items, cases, "fts5") if available else None,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "holdout", "all"), default="all")
    print(json.dumps(evaluate(parser.parse_args().split), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
