"""Collectors for HTML, REST and RSS. Only fixed public endpoints are requested."""

import json
import os
import re
import time
from datetime import UTC, date, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup
from defusedxml import ElementTree as ET

from .domain import Item, clean, now, today

HF = "https://huggingface.co"
DAILY = HF + "/papers"
GITHUB = "https://api.github.com/search/repositories"
MODELS = HF + "/api/models"
NEWS = "https://openai.com/news/rss.xml"
UA = "AI-Radar/1.0 (+https://github.com/han-dreamer/ai-radar)"


class SourceError(Exception):
    """Message safe to display in the UI."""


def num(x):
    try:
        return int(x or 0)
    except (ValueError, TypeError, OverflowError):
        return -1


def parse_papers(body):
    """Read visible HTML for title/permalink, then join card metadata by paper ID."""
    soup = BeautifulSoup(body, "html.parser")
    state = soup.select_one('[data-target="DailyPapers"][data-props]')
    if not state:
        raise SourceError("论文列表结构已变，缺少 DailyPapers 元数据")
    data = json.loads(state["data-props"])
    day = date.fromisoformat(data["dateString"])
    meta = {p["paper"]["id"]: p for p in data.get("dailyPapers", [])}
    rows = []
    for link in soup.select("article h3 a[href^='/papers/']"):
        pid = link["href"].split("/")[-1]
        p = meta.get(pid, {})
        paper = p.get("paper", {})
        rows.append(
            Item(
                "paper",
                DAILY + "/" + pid if re.fullmatch(r"\d{4}\.\d{4,5}", pid) else "",
                clean(link.get_text(" ", strip=True), 300),
                clean(p.get("summary") or paper.get("summary")),
                day.isoformat(),
                num(paper.get("upvotes")),
                clean(paper.get("githubRepo"), 150),
            )
        )
    if meta and not rows:
        raise SourceError("未识别论文卡片，请检查 HTML 选择器")
    prev = data.get("prevDate")
    return rows, day, date.fromisoformat(prev) if prev else None


def parse_repos(data):
    return [
        Item(
            "repo",
            clean(p.get("html_url")),
            clean(p.get("full_name"), 200),
            clean(p.get("description")),
            clean(p.get("created_at"))[:10],
            num(p.get("stargazers_count")),
            clean(
                " · ".join(
                    filter(
                        None,
                        [
                            p.get("language"),
                            (p.get("license") or {}).get("spdx_id"),
                            *p.get("topics", [])[:6],
                        ],
                    )
                ),
                200,
            ),
        )
        for p in data["items"]
    ]


def parse_models(data):
    rows = []
    for p in data:
        mid = clean(p.get("id"), 200)
        tags = p.get("tags", [])
        parts = [
            p.get("pipeline_tag"),
            p.get("library_name"),
            *(x for x in tags if x.startswith("license:")),
        ]
        rows.append(
            Item(
                "model",
                HF + "/" + mid,
                mid,
                clean(" · ".join(dict.fromkeys(filter(None, parts)))),
                clean(p.get("createdAt"))[:10],
                num(p.get("likes")),
                clean(", ".join(tags[:12]), 220),
            )
        )
    return rows


def parse_news(body):
    rows = []
    for p in ET.fromstring(body).findall("./channel/item"):
        try:
            day = parsedate_to_datetime(p.findtext("pubDate") or "").astimezone(UTC).date().isoformat()
        except (ValueError, TypeError, OverflowError):
            day = ""
        rows.append(
            Item(
                "news",
                clean(p.findtext("link")).split("?")[0],
                clean(p.findtext("title"), 300),
                clean(p.findtext("description")),
                day,
                0,
                clean(p.findtext("category"), 80),
            )
        )
    return rows[:150]


class Fetcher:
    def __init__(self, client):
        self.client = client
        self.last = {}
        self.delay = 1.0

    def get(self, url, params=None):
        host = urlsplit(url).netloc
        if host not in {"huggingface.co", "api.github.com", "openai.com"}:
            raise SourceError("采集域名不受支持")
        headers = {"User-Agent": UA}
        token = os.getenv("RADAR_GITHUB_TOKEN")
        if host == "api.github.com" and token:
            headers["Authorization"] = "Bearer " + token
        for attempt in range(2):
            wait = self.delay - (time.monotonic() - self.last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            self.last[host] = time.monotonic()
            try:
                with self.client.stream("GET", url, params=params, headers=headers) as r:
                    if r.status_code in (429, 403):
                        raise SourceError(f"HTTP {r.status_code}，访问受限，请稍后重试")
                    if r.status_code >= 500 and not attempt:
                        continue
                    if r.is_redirect and url == DAILY:
                        target = urljoin(url, r.headers["location"])
                        if re.fullmatch(DAILY + r"/date/\d{4}-\d{2}-\d{2}", target):
                            return self.get(target)
                    if r.status_code != 200:
                        raise SourceError(f"HTTP {r.status_code}")
                    buf = bytearray()
                    for part in r.iter_bytes(65536):
                        buf.extend(part)
                        if len(buf) > 8 * 1024**2:
                            raise SourceError("响应超过 8 MB 上限")
                    return bytes(buf)
            except httpx.TransportError as e:
                if attempt:
                    raise SourceError("连接失败或超时，已重试一次") from e
        raise SourceError("请求失败")

    def papers(self, pages):
        rules = RobotFileParser()
        rules.parse(self.get(HF + "/robots.txt").decode().splitlines())
        self.delay = max(1, rules.crawl_delay(UA) or 1)
        url = DAILY
        for _ in range(pages):
            if not rules.can_fetch(UA, url):
                raise SourceError("robots.txt 禁止采集此路径")
            rows, day, prev = parse_papers(self.get(url))
            yield rows
            if not prev or prev >= day or (today() - prev).days >= 30:
                break
            url = f"{DAILY}/date/{prev.isoformat()}"

    def batches(self, source, pages, keyword=""):
        if source == "paper":
            yield from self.papers(pages)
        elif source == "news":
            yield parse_news(self.get(NEWS))
        elif source == "model":
            params = {"limit": 100, "sort": "trendingScore"}
            if keyword:
                params.update(search=keyword, sort="likes", limit=40)
            yield parse_models(json.loads(self.get(MODELS, params)))
        elif source == "repo":
            recent = (today() - timedelta(days=29)).isoformat()
            terms = [keyword] if keyword else ["topic:llm", "topic:ai-agent"]
            for term in terms:
                params = {
                    "q": f"{term} created:>={recent} archived:false",
                    "sort": "stars",
                    "per_page": 50,
                }
                data = json.loads(self.get(GITHUB, params))
                yield parse_repos(data)
                if data.get("incomplete_results"):
                    raise SourceError("GitHub 标记结果不完整")
        else:
            raise SourceError("未知来源")


def collect(store, source, pages=2, keyword="", client=None):
    """Commit successful pages even if a later page fails. Never log request secrets."""
    stamp = now()
    start = time.monotonic()
    fetched = added = rejected = batches = 0
    kind = "research" if keyword else ("backfill" if source == "paper" and pages > 11 else "routine")
    run_id = store.begin(source, stamp, kind)
    detail = {"research": "按需检索", "backfill": "历史回溯", "routine": "常规采集"}[kind]
    status = "ok"
    own = client is None
    client = client or httpx.Client(timeout=12, follow_redirects=False)
    try:
        for items in Fetcher(client).batches(source, pages, keyword):
            count, bad = store.ingest(items, run_id=run_id, kind=kind)
            fetched += len(items)
            added += count
            rejected += bad
            batches += 1
        if not keyword and not fetched:
            raise SourceError("本次未提取到条目，请核对来源")
        if rejected:
            status = "partial" if rejected < fetched else "error"
        detail += f" · {batches} 页"
    except Exception as e:
        status = "partial" if fetched > rejected else "error"
        detail = str(e) if isinstance(e, SourceError) else f"解析失败 ({type(e).__name__})"
    finally:
        if own:
            client.close()
    store.finish(run_id, status, fetched, added, rejected, time.monotonic() - start, detail)
    return dict(
        run_id=run_id,
        source=source,
        status=status,
        fetched=fetched,
        added=added,
        rejected=rejected,
        detail=detail,
    )
