"""Run with the v1.0 package on PYTHONPATH to regenerate the archived top five."""

import json
from datetime import date, timedelta
from pathlib import Path

from radar.agent import choose, plan_for, retrieve
from radar.domain import HOSTS, Item

ROOT = Path(__file__).resolve().parent
if hasattr(plan_for("agent"), "all_topics"):
    raise SystemExit("Please put the v1.0 checkout (58c0a5d) on PYTHONPATH")
end = date(2024, 12, 31)
items = []
for d in json.loads((ROOT / "records.json").read_text("utf8")):
    if d["age"] >= 14:
        continue
    s = d["source"]
    item = Item(
        s,
        f"https://{HOSTS[s]}/example/{d['id']}",
        d["title"],
        "",
        (end - timedelta(days=d["age"])).isoformat(),
        d["metric"],
        d["extra"],
    )
    items.append({**vars(item), "id": d["id"], "tags": item.tags, "score": item.score(end)})

result = {}
for case in json.loads((ROOT / "questions.json").read_text("utf8")):
    question = case["question"]
    result[question] = [row["id"] for row in choose(retrieve(items, plan_for(question)))[:5]]
print(json.dumps(result, ensure_ascii=False, indent=2))
