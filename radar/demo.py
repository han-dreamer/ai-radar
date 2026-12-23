"""Generate reproducible, explicitly fictional, network-free classroom data."""

import random
from datetime import timedelta

from .domain import HOSTS, SOURCES, Item, now, today

SAMPLES = [
    ("AI Agent", "多智能体在日程协作中的任务分配", "agent-planner", "Agent-Flow"),
    ("RAG 检索", "混合检索如何改善长文档问答", "rag-notes", "RAG-Embed"),
    ("机器人", "具身机器人在仿真中的路径规划", "robot-sim", "Robot-Base"),
    ("多模态", "多模态语境下的视觉语言对齐", "multimodal-kit", "Vision-Language"),
    ("代码生成", "代码生成质量的自动评测", "code-eval", "Coder"),
    ("推理加速", "量化推理在移动设备上的实践", "inference-kit", "Quantized"),
    ("语音音频", "低时延语音理解与转写", "speech-lab", "Audio-Lite"),
]


def seed(store):
    if store.items(1, scope="fixed") and store.items(
        1, scope="fixed", as_of=today() - timedelta(days=1)
    ):
        return
    rng = random.Random(73)
    for source in SOURCES:
        rows = []
        for i in range(30):
            for n in range(rng.randint(1, 10 if source == "paper" else 5)):
                topic, name, repo, model = rng.choice(SAMPLES)
                day = today() - timedelta(days=i)
                seq = f"{day:%m%d}-{n + 1}"
                title = {
                    "paper": f"{name} · 实验 {seq}",
                    "repo": f"radar-lab/{repo}-{seq}",
                    "model": f"Radar/{model}-{seq}",
                    "news": f"{name} · 技术通讯 {seq}",
                }[source]
                rows.append(
                    Item(
                        source,
                        f"https://{HOSTS[source]}/demo/{source}/{seq}",
                        title,
                        f"{topic} · 这是本地生成的虚构样本，用于体验搜索、分类和研究报告。",
                        day.isoformat(),
                        rng.randint(1, 200) if source != "news" else 0,
                        f"https://github.com/radar-demo/{repo}-{seq}"
                        if source == "paper" and n % 3 != 2
                        else "",
                    )
                )
        run_id = store.begin(source, now(), "routine")
        added = bad = 0
        for event in sorted({r.day for r in rows}):
            new, rejected = store.ingest(
                [r for r in rows if r.day == event], run_id=run_id, stamp=event + "T00:00:00+00:00"
            )
            added += new
            bad += rejected
        store.finish(run_id, "ok", len(rows), added, bad, 0, "离线模拟数据")
