"""Parse local questions into a validated, editable plan, independent of the network."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .domain import TOPICS, repository, topics

Short = Annotated[str, Field(min_length=1, max_length=60)]


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    terms: list[Short] = Field(default_factory=list, max_length=5)
    all_topics: list[Short] = Field(default_factory=list, max_length=len(TOPICS))
    any_topics: list[Short] = Field(default_factory=list, max_length=len(TOPICS))
    exclude_topics: list[Short] = Field(default_factory=list, max_length=len(TOPICS))
    sources: list[Literal["paper", "repo", "model", "news"]] = Field(default_factory=list, max_length=4)
    repo_link: Literal["either", "present", "missing"] = "either"
    days: int = Field(default=14, ge=1, le=30)
    limit: int = Field(default=8, ge=1, le=8)
    pending: list[Short] = Field(default_factory=list, max_length=8)
    min_stars: int = Field(default=0, ge=0, le=10**9)
    order: Literal["relevance", "latest", "heat"] = "relevance"
    language: Short | None = None

    @field_validator("all_topics", "any_topics", "exclude_topics")
    @classmethod
    def known(cls, values):
        if any(t not in TOPICS for t in values):
            raise ValueError("未知主题")
        return list(dict.fromkeys(values))

    @property
    def labels(self):
        return self.all_topics + self.any_topics


STOP = set(
    "ai a the of and in or for github hugging face huggingface hf open source papers model models recent trending top news projects paper openai with without not exclude excluding has from local deployment last days day find me show on no but only about repos code repository repositories research latest star stars support".split()
)
KINDS = {
    "paper": r"论文|papers?",
    "model": r"模型库|模型发布|模型权重|hugging ?face|(?<!大)(?<!言)模型(?!训练|推理)|\bmodels?\b",
    "repo": r"仓库|开源项目|开源库|github|项目|\brepo",
    "news": r"新闻|动态|资讯|openai",
}
MISSING = r"(?:没有|无|未(?:找到|提供|附|公开)?|不带|不含|without\s+|no\s+)\s*(?:github\s*)?(?:代码|源码|实现|仓库|code|repo)(?:链接|仓库)?"
PRESENT = r"(?:(?:附带|附有|附|提供了?|带有|有|含|带|公开了?|开源了?|with|has)\s*(?:github\s*)?(?:源代码|代码|源码|仓库|实现|code|repo)(?:链接|仓库)?|github\s*(?:代码|仓库|链接)|代码链接)(?!生成)"
NEG = r"(?:排除|不包括|不包含|不要|去掉|除去|过滤掉|不含|excluding\s+|exclude\s+|without\s+|not\s+)([^，。；,;！？?的]+)"
FILLER = r"近期|最近|过去|有哪[些个]|什么|哪些|最热[门点]?|热门|趋势|技术|热点|最新|推荐|帮我|调研|分析|对比|看看|值得|关注|整理|研究|一下|介绍|开源|的|请|有什么|如何|进展|这|发布|总结|给我|筛选|查找|所有|只看|[，。？\s]|"


def parse(question, days=14):
    s = question.strip().lower()
    pending = []
    window = re.search(r"(?:最近|过去|近|last\s*)?\s*(\d+)\s*(?:天|日|days?)", s)
    if window:
        days = int(window[1])
        s = s.replace(window[0], " ")
    else:
        for phrase, n in [
            ("最近一个月", 30),
            ("近一个月", 30),
            ("近两周", 14),
            ("最近一周", 7),
            ("近一周", 7),
            ("本周", 7),
            ("last week", 7),
            ("今天", 1),
        ]:
            if phrase in s:
                days = n
                s = s.replace(phrase, " ")
                break
    if days not in range(1, 31):
        days = min(30, max(days, 1))
        pending.append("时间窗口已限制到 1–30 天")
    limit = re.search(
        r"(?:top\s*|前|给我|推荐|列出|挑选?|找)?\s*(\d+)\s*(?:个|篇|条|项)|top\s*(\d+)", s
    )
    size = min(8, max(1, int(limit[1] or limit[2]))) if limit else 8
    if limit:
        s = s.replace(limit[0], " ")
    stars = re.search(r"stars?\s*(?:数|至少|大于等于|大于|>=|>|不低于|\s)*\s*(\d+)", s)
    minimum = 0
    if stars:
        minimum = min(10**9, int(stars[1]) + int(bool(re.search(r"大于(?!等于)|>(?!=)", stars[0]))))
        s = s.replace(stars[0], " ")
    link = "either"
    for pattern, value in [(MISSING, "missing"), (PRESENT, "present")]:
        if re.search(pattern, s):
            link = value
            s = re.sub(pattern, " ", s)
            break
    for rx, reason in [
        (r"本地(?:部署|运行)|离线运行|local deployment", "本地部署"),
        (r"显存|硬件|gpu|内存|\d+\s*gb", "硬件要求"),
        (r"windows|linux|macos|系统兼容", "系统兼容性"),
        (r"商用|许可证|license|mit\b|apache", "许可证与用途"),
        (r"可复现|复现|试跑", "实际复现"),
    ]:
        if re.search(rx, s):
            pending.append(reason)
            s = re.sub(rx, " ", s)
    exclude = []

    def remove(match):
        exclude.extend(topics(match[1]))
        return " "

    # Keep source nouns when a negative phrase precedes the noun.
    source_text = s
    s = re.sub(NEG, remove, s)
    sources = [k for k, rx in KINDS.items() if re.search(rx, source_text)]
    if "paper" in sources and link != "either":
        sources = ["paper"]
    if minimum:
        sources = ["repo"]
    lang = re.search(r"(?<![a-z])(python|typescript|javascript|rust|golang|java)(?![a-z])", s)
    language = None
    if lang and "repo" in sources:
        language = lang[1].replace("golang", "go")
        s = s.replace(lang[0], " ")
    labels = [question] if question in TOPICS else topics(s)
    terms = [
        w
        for w in re.findall(r"[a-z][a-z0-9.+_-]{0,39}", s)
        if w not in STOP
        and question not in TOPICS
        and (not topics(w) or w in {"qwen", "llama", "deepseek", "gpt", "codex", "mcp"})
    ]
    if (
        not labels
        and not terms
        and not exclude
        and link == "either"
        and not (pending or language or minimum)
    ):
        rest = re.sub(FILLER + "|".join(KINDS.values()), "", s)
        terms = re.findall(r"[\u4e00-\u9fff]{2,20}", rest)
    either = bool(re.search(r"或|\bor\b", s))
    order = "latest" if "最新" in s or "latest" in s else "heat" if "热度" in s else "relevance"
    return Plan(
        terms=list(dict.fromkeys(terms))[:5],
        sources=sources,
        days=days,
        limit=size,
        order=order,
        all_topics=[] if either else labels,
        any_topics=labels if either else [],
        exclude_topics=exclude,
        repo_link=link,
        pending=pending,
        min_stars=minimum,
        language=language,
    )


def accepts(r, plan):
    if plan.sources and r["source"] not in plan.sources:
        return False
    tags = set(r["tags"])
    if not tags.issuperset(plan.all_topics) or tags.intersection(plan.exclude_topics):
        return False
    if plan.any_topics and not tags.intersection(plan.any_topics):
        return False
    if plan.repo_link != "either" and bool(repository(r)) != (plan.repo_link == "present"):
        return False
    if plan.min_stars and (r["source"] != "repo" or r["metric"] < plan.min_stars):
        return False
    return not plan.language or (
        r["source"] == "repo" and r["extra"].split(" · ")[0].casefold() == plan.language.casefold()
    )


def term_pattern(term, boundaries):
    word = term.casefold()
    pattern = re.escape(word)
    if boundaries and re.fullmatch(r"[a-z][a-z0-9.+_-]*", word):
        # Model names often carry a version number directly after the alphabetic stem.
        tail = r"(?![a-z])" if word[-1].isalpha() else r"(?![a-z0-9])"
        pattern = r"(?<![a-z0-9])" + pattern + tail
    return re.compile(pattern)


def retrieve(items, plan, counts=None, *, boundaries=True):
    patterns = [term_pattern(t, boundaries) for t in plan.terms]
    matches = []
    eligible = 0
    for r in items:
        if not accepts(r, plan):
            continue
        eligible += 1
        text = (r["title"] + " " + r["summary"] + " " + r["extra"]).casefold()
        words = sum(bool(rx.search(text)) for rx in patterns)
        if plan.terms and not words:
            continue
        bonus = sum(bool(rx.search(r["title"].casefold())) for rx in patterns)
        matches.append((2 * words + 2 * bonus + len(set(plan.labels) & set(r["tags"])), r))
    if counts is not None:
        counts.update(window=len(items), eligible=eligible, matched=len(matches))

    def key(pair):
        relevance, r = pair
        if plan.order == "latest":
            return (r["day"], r["score"])
        if plan.order == "heat":
            return (r["score"], r["day"])
        return (relevance, r["score"], r["day"])

    return [r for _, r in sorted(matches, key=key, reverse=True)]
