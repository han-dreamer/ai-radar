"""Week-over-week change in sample share, excluding the partial UTC day."""

from collections import Counter
from datetime import timedelta

from .domain import TOPICS, today


def weekly(items, end=None):
    end = end or today()
    groups = []
    for offset in (7, 14):
        a = (end - timedelta(days=offset)).isoformat()
        b = (end - timedelta(days=offset - 7)).isoformat()
        rows = [r for r in items if a <= r["day"] < b]
        if len(rows) < 20 or len({r["day"] for r in rows}) < 4:
            return []
        groups.append((len(rows), Counter(t for r in rows for t in r["tags"])))
    (size, new), (previous, old) = groups
    result = []
    for t in TOPICS:
        if new[t] < 5:
            continue
        change = round(100 * (new[t] / size - old[t] / previous), 2)
        result.append(
            dict(topic=t, current=new[t], size=size, before=old[t], previous=previous, delta=change)
        )
    return sorted(result, key=lambda r: -r["delta"])


def comparison(items, plan, end=None):
    if (
        plan.terms
        or plan.sources
        or plan.exclude_topics
        or plan.repo_link != "either"
        or len(plan.labels) > 1
        or plan.language
        or plan.min_stars
    ):
        return ""
    rows = weekly(items, end)
    if not rows:
        return ""
    matches = (
        [r for r in rows if r["topic"] in plan.labels]
        if plan.labels
        else [r for r in rows if r["delta"] > 0]
    )
    if not matches:
        return ""
    text = "，".join(
        f"{r['topic']} {r['before']}/{r['previous']} → {r['current']}/{r['size']}（{r['delta']:+.2f} 个百分点）"
        for r in matches[:3]
    )
    return f"固定采集样本中最近两个完整的 7 天窗口（不含今天），主题占比从前一周到后一周的变化为 {text}。结果受来源构成和缺测影响，已剔除研究补采与历史回溯。"
