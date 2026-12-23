"""Shared event dates, topic rules and validation at the ingestion boundary."""

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from urllib.parse import urlsplit

SOURCES = {"paper": "Daily Papers", "repo": "GitHub", "model": "Hugging Face", "news": "OpenAI"}
LABELS = {"paper": "论文", "repo": "开源项目", "model": "模型", "news": "动态"}
HOSTS = {
    "paper": "huggingface.co",
    "model": "huggingface.co",
    "repo": "github.com",
    "news": "openai.com",
}
# A record may cover several topics. Order is also used for stable display.
TOPICS = {
    "AI Agent": r"\bagent(?:ic|s)?\b|tool[- ]use|tool calling|\bmcp\b|智能体|多代理|工具调用",
    "多模态": r"multimodal|multi.modal|vision.language|\bvlms?\b|image.text|多模态|视觉语言",
    "推理能力": r"\breason(?:er|ing)?\b|chain.of.thought|\bcot\b|思维链|逻辑推理|推理能力",
    "大语言模型": r"\bllms?\b|language models?|text.generation|\bgpt\b|qwen|deepseek|llama|大(?:语言)?模型",
    "代码生成": r"\bcod(?:e|ing|er|ex)\b|software engineering|program synthesis|代码|编程",
    "图像生成": r"diffusion|image generation|text.to.image|图像生成|文生图|扩散模型",
    "视频生成": r"video generation|text.to.video|video synthesis|视频生成|文生视频",
    "机器人": r"robot|embodied|manipulation|机器人|具身",
    "RAG 检索": r"\brag\b|retrieval|embedding|vector database|检索|向量库",
    "模型训练": r"fine.tun|finetun|reinforcement learning|\brlhf\b|distillation|\blora\b|微调|蒸馏|强化学习",
    "推理加速": r"inference|quantiz|accelerat|kv.cache|推理加速|量化|本地部署",
    "语音音频": r"speech|audio|voice|\btts\b|语音|音频",
    "评测基准": r"benchmark|evaluation|leaderboard|评测|基准测试",
}
PATTERNS = {t: re.compile(p, re.I) for t, p in TOPICS.items()}


def topics(text):
    # Python treats Han and Latin characters alike for \b. Separate mixed-script queries.
    text = re.sub(r"(?<=[A-Za-z])(?=[\u4e00-\u9fff])|(?<=[\u4e00-\u9fff])(?=[A-Za-z])", " ", text)
    return [t for t, rx in PATTERNS.items() if rx.search(text.replace("_", " "))]


def clean(value, limit=600):
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def today():
    return datetime.now(UTC).date()


def repo_slug(url):
    match = re.fullmatch(
        r"https://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100})/?", url or "", re.I
    )
    return match[1].lower() if match and match[1].split("/")[1] not in {".", ".."} else None


def repository(row):
    if row["source"] == "paper":
        return repo_slug(row["extra"])
    return repo_slug(row["url"]) if row["source"] == "repo" else None


def allowed(url, source):
    try:
        u = urlsplit(url)
        return (
            u.scheme == "https"
            and u.netloc == HOSTS[source]
            and bool(u.path.strip("/"))
            and not re.search(r"[\s\\]", url)
        )
    except (ValueError, KeyError):
        return False


@dataclass(frozen=True)
class Item:
    source: str
    url: str
    title: str
    summary: str
    day: str
    metric: int = 0
    extra: str = ""

    @property
    def id(self):
        return hashlib.sha256(self.url.encode()).hexdigest()[:20]

    def valid(self):
        try:
            return bool(
                self.title
                and allowed(self.url, self.source)
                and date(2000, 1, 1) <= date.fromisoformat(self.day) <= today()
                and self.day == date.fromisoformat(self.day).isoformat()
                and 0 <= self.metric < 2**63
            )
        except (TypeError, ValueError):
            return False

    @property
    def tags(self):
        return topics(self.title + " " + self.extra + " " + self.summary[:280])

    def score(self, as_of):
        # Saturating, source-specific popularity plus a time discount. Not a daily growth rate.
        scale = {"paper": 100, "repo": 3000, "model": 500, "news": 1}[self.source]
        quality = min(1, math.log1p(self.metric) / math.log1p(scale)) if self.source != "news" else 0.5
        age = max(0, (as_of - date.fromisoformat(self.day)).days)
        return round(100 * (0.32 + 0.68 * quality) * 2 ** (-age / 10), 1)
