"""Inspect only public repository metadata and README text. Never run third-party code."""

import base64
import json
import os
import re
import time
from datetime import datetime, timedelta

import httpx

from .domain import clean, now, repo_slug
from .sources import UA

FIELDS = {
    "install": r"\b(?:pip3? install|uv (?:sync|pip)|conda (?:env |create|install)|npm (?:install|ci)|docker (?:run|compose)|poetry install|installation)\b|安装步骤",
    "weights": r"huggingface\.co/[\w.-]+/|model weights?|download (?:the )?(?:model|checkpoint)|模型权重|预训练模型",
    "hardware": r"\b(?:GPU|VRAM|CUDA|NVIDIA|CPU only|[AH][18]00)\b|\d+\s*(?:GiB|GB)|显存",
    "dataset": r"datasets?/|dataset download|download (?:the )?data|数据集",
    "local": r"local deployment|run (?:it )?locally|self.host|本地部署|本地运行",
}


class Limited(Exception):
    pass


def extract(text):
    hits = {}
    for n, line in enumerate(text.splitlines(), 1):
        if len(line) > 1000 or line.lstrip().startswith(("![", "[!", "<img")):
            continue
        for key, rx in FIELDS.items():
            if key not in hits and re.search(rx, line, re.I):
                hits[key] = {"line": n, "text": clean(line, 200)}
    return hits


def parse_readme(doc, slug):
    if doc.get("encoding") != "base64":
        raise ValueError("unsupported format")
    text = base64.b64decode(doc["content"]).decode("utf-8", errors="replace")
    url = doc.get("html_url", "")
    if not url.lower().startswith("https://github.com/" + slug + "/blob/"):
        url = f"https://github.com/{slug}#readme"
    return {"readme": url, "signals": extract(text)}


def github(client, slug, readme=False):
    url = "https://api.github.com/repos/" + slug + ("/readme" if readme else "")
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if token := os.environ.get("RADAR_GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    with client.stream("GET", url, headers=headers, follow_redirects=False) as r:
        if r.status_code in {429, 403}:
            raise Limited
        if r.status_code != 200:
            return None, r.status_code
        buf = bytearray()
        for part in r.iter_bytes(65536):
            buf.extend(part)
            if len(buf) > 2 * 1024**2:
                raise ValueError("too large")
        return json.loads(buf), 200


def inspect_repo(client, slug):
    result = dict(slug=slug, checked=now(), state="unknown", signals={}, requests=0)
    try:
        result["requests"] += 1
        meta, status = github(client, slug)
        if (
            not meta
            or meta.get("private") is not False
            or str(meta.get("full_name", "")).lower() != slug
        ):
            result.update(
                state="unavailable" if status == 404 else "unknown",
                reason=f"元数据未确认 · HTTP {status}",
            )
            return result
        result.update(
            state="accessible",
            archived=meta.get("archived"),
            stars=meta.get("stargazers_count"),
            license=(meta.get("license") or {}).get("spdx_id"),
            pushed=meta.get("pushed_at"),
            language=meta.get("language"),
        )
        time.sleep(1)
        result["requests"] += 1
        doc, status = github(client, slug, True)
        if doc:
            result.update(parse_readme(doc, slug))
        else:
            result["reason"] = f"未取得 README · HTTP {status}"
    except Limited:
        result.update(limited=True, reason="访问受限，后续请求暂停")
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        result.update(reason="连接或解析失败，请稍后重试")
    return result


def sample(slug):
    # Clearly labeled synthetic evidence. No fabricated links to real projects.
    variants = [
        ("Python", "MIT", "uv sync\nRun locally on CPU only"),
        (
            "Python",
            "Apache-2.0",
            "pip install -r requirements.txt\nCUDA · 8 GB\nDownload model weights",
        ),
        ("Rust", None, "Dataset download\nLocal deployment"),
    ]
    language, license_id, doc = variants[sum(slug.encode()) % len(variants)]
    return dict(
        slug=slug,
        state="demo",
        signals=extract(doc),
        license=license_id,
        language=language,
        archived=False,
        requests=0,
        checked=now(),
    )


def inspect_items(db, ids, *, online=False, demo=False, client=None):
    if len(ids) > 5:
        raise ValueError("单次最多核验 5 个项目")
    results = []
    halted = False
    own = client is None
    if own and online and not demo:
        client = httpx.Client(timeout=8)
    try:
        for uid in dict.fromkeys(ids):
            with db.db() as c:
                entry = c.execute(
                    """SELECT l.*,i.title,rc.payload FROM repo_links l JOIN items i ON i.id=l.item_id
                   LEFT JOIN repo_cache rc ON l.slug=rc.slug WHERE item_id=?""",
                    (uid,),
                ).fetchone()
            if (
                not entry
                or not repo_slug(entry["original"])
                or repo_slug(entry["original"]) != entry["slug"]
            ):
                results.append(dict(item_id=uid, requests=0, state="unlinked", signals={}))
                continue
            slug = entry["slug"]
            data = json.loads(entry["payload"]) if entry["payload"] else {}
            expired = True
            if data:
                age = datetime.fromisoformat(now()) - datetime.fromisoformat(data["checked"])
                expired = age >= timedelta(hours=24) or (
                    data.get("limited") and age >= timedelta(minutes=5)
                )
                halted |= bool(data.get("limited") and not expired)
                data.update(cached=True, expired=expired, requests=0)
            if demo:
                data = sample(slug)
            elif online and expired and not halted:
                if any(r["requests"] for r in results):
                    time.sleep(1)
                data = inspect_repo(client, slug)
                halted = bool(data.get("limited"))
                with db.db() as c:
                    c.execute(
                        "INSERT OR REPLACE INTO repo_cache VALUES(?,?,?)",
                        (slug, data["checked"], json.dumps(data, ensure_ascii=False)),
                    )
                    c.execute(
                        "INSERT INTO repo_checks(slug,checked,payload) VALUES(?,?,?)",
                        (slug, data["checked"], json.dumps(data, ensure_ascii=False)),
                    )
            elif not data:
                data = dict(slug=slug, requests=0, state="pending", signals={})
            if halted and data["requests"] == 0 and expired:
                data["reason"] = "访问受限，等待核验"
            results.append(dict(data, item_id=uid, basis=entry["basis"], title=entry["title"]))
        return results
    finally:
        if own and client is not None:
            client.close()
