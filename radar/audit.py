"""Reproduce the data-quality summary and an optional isolated agent comparison."""

import argparse
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from .agent import research
from .app import ROOT, Collector
from .domain import SOURCES, Item, today
from .storage import Store
from .trends import weekly


def measure(rows, as_of=None):
    by_source = {}
    for s in SOURCES:
        group = [x for x in rows if x["source"] == s]
        by_source[s] = dict(
            count=len(group),
            with_summary=sum(bool(x["summary"]) for x in group),
            tagged=sum(bool(x["tags"]) for x in group),
            days=len({x["day"] for x in group}),
        )
    return dict(
        as_of=(as_of or today()).isoformat(),
        window_days=30,
        total=len(rows),
        distinct_urls=len({x["url"] for x in rows}),
        sources=by_source,
        weekly=weekly(rows, as_of),
    )


def compare(rows, question, online=False, as_of=None):
    """Replay a query on a copy. The source database receives no new entries or reports."""
    with TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "probe.db")
        store.ingest(
            (Item(**{key: r[key] for key in Item.__annotations__}) for r in rows),
            stamp=as_of.isoformat() if as_of else None,
        )
        result = {}
        for mode in ["local", "online"] if online else ["local"]:
            supplement = Collector(store).supplement if mode == "online" else None
            run = list(research(store, question, 14, supplement, as_of=as_of))[-1]["result"]
            result[mode] = dict(
                total=run["total"],
                evidence_sources=sorted({x["source"] for x in run["evidence"]}),
                evidence_urls=[x["url"] for x in run["evidence"]],
                trace=run["trace"],
            )
        return result


def main():
    p = argparse.ArgumentParser(description="近 30 天数据质量与 Agent 对比实验")
    p.add_argument("--probe", help="在临时库中研究指定问题，研究窗口默认 14 天，可在问题中指定")
    p.add_argument(
        "--online", action="store_true", help="允许对照组按需向 GitHub 和 Hugging Face 发送检索词"
    )
    p.add_argument("--demo", action="store_true", help="分析离线演示数据")
    p.add_argument("--as-of", type=date.fromisoformat, help="UTC 截止日 YYYY-MM-DD")
    p.add_argument(
        "--scope", choices=["all", "fixed", "library", "legacy", "backfill"], default="library"
    )
    args = p.parse_args()
    if args.as_of and args.online:
        p.error("历史重放不允许联网")
    if args.online and (not args.probe or args.demo):
        p.error("--online 只能与真实库的 --probe 一起使用")
    path = ROOT / "data" / ("demo.db" if args.demo else "radar.db")
    if not path.exists():
        p.error("请先运行对应模式的 AI Radar")
    rows = Store(path).items(as_of=args.as_of, scope=args.scope)
    out = measure(rows, args.as_of)
    out["scope"] = args.scope
    out["demo"] = args.demo
    if args.probe:
        out["probe"] = compare(rows, args.probe, args.online, args.as_of)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
