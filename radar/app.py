"""Single-user loopback application. One collector at a time, no credentials in the browser."""

import json
from datetime import date
from pathlib import Path
from threading import Lock, Thread
from time import monotonic
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import digests
from .agent import model_ready, plan_for, research
from .demo import seed
from .domain import SOURCES, TOPICS, today
from .query import Plan
from .repositories import inspect_items
from .sources import collect
from .storage import Store
from .trends import weekly

ROOT = Path(__file__).resolve().parents[1]


class Job(BaseModel):
    source: str = "all"
    pages: int = Field(default=2, ge=1, le=22)


class Research(BaseModel):
    question: str = Field(min_length=1, max_length=260)
    days: int = Field(default=14, ge=1, le=30)
    plan: Plan | None = None
    online: bool = False
    model: bool = False


class Subscription(BaseModel):
    title: str = Field(min_length=1, max_length=260)
    plan: Plan


class Inspection(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=5)
    online: bool = False


class Bookmark(BaseModel):
    saved: bool


class Collector:
    def __init__(self, store):
        self.store = store
        self.lock = Lock()
        self.current = ""
        self.recent = {}

    def one(self, src, pages, keyword=""):
        key = (src, keyword.lower(), pages)
        if key in self.recent and monotonic() - self.recent[key][0] < 60:
            return dict(run_id=self.recent[key][1], added=0, detail="相同任务一分钟内已执行，使用缓存")
        self.current = src
        result = collect(self.store, src, pages, keyword)
        if result.get("status") == "ok":
            self.recent[key] = (monotonic(), result.get("run_id"))
        return result

    def start(self, job, *, scheduled=False):
        if job.source != "all" and job.source not in SOURCES:
            raise HTTPException(400, "未知数据源")
        if not self.lock.acquire(blocking=False):
            if scheduled:
                return
            raise HTTPException(409, "已有采集任务运行中")
        order = ["repo", "model", "news", "paper"] if job.source == "all" else [job.source]

        def run():
            try:
                for src in order:
                    self.one(src, job.pages if src == "paper" else 1)
                if scheduled:
                    digests.publish_due(self.store)
            finally:
                self.current = ""
                self.lock.release()

        Thread(target=run, daemon=True).start()

    def supplement(self, src, keyword):
        if not self.lock.acquire(blocking=False):
            return dict(added=0, detail="采集器忙，本次跳过")
        try:
            return self.one(src, 1, keyword)
        finally:
            self.current = ""
            self.lock.release()


def create_app(path=None, demo=False, auto=False):
    db = Store(path or ROOT / "data" / ("demo.db" if demo else "radar.db"))
    engine = Collector(db)
    if demo:
        seed(db)
    elif auto and not db.items(30):
        engine.start(Job(pages=11))
    app = FastAPI(title="AI Radar", docs_url="/api/docs", redoc_url=None)
    app.state.store = db
    app.state.engine = engine
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and (
            (origin and urlsplit(origin).netloc != request.headers.get("host"))
            or request.headers.get("content-type", "").split(";")[0] != "application/json"
        ):
            return JSONResponse({"detail": "仅接受同源 JSON 请求"}, status_code=403)
        res = await call_next(request)
        if not request.url.path.startswith("/api/docs"):
            res.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Cache-Control"] = "no-store"
        return res

    @app.get("/api/status")
    def status():
        return {
            "demo": demo,
            "today": today().isoformat(),
            "model": not demo and model_ready(),
            "running": engine.lock.locked(),
            "current": engine.current,
            "runs": db.runs(),
            "freshness": db.freshness(),
            "topics": list(TOPICS),
        }

    @app.get("/api/feed")
    def feed(scope: Literal["fixed", "library", "legacy", "backfill"] = "fixed"):
        items = db.items(30, scope=scope)
        return {
            "items": items,
            "scope": scope,
            "saved": db.items(saved=True),
            "weekly": weekly(items),
            "watches": db.watches(),
        }

    @app.put("/api/watch/{tag}")
    def watch(tag: str, bookmark: Bookmark):
        if tag not in TOPICS:
            raise HTTPException(400, "未知主题")
        db.watch(tag, bookmark.saved)
        return db.watches()

    @app.get("/api/origins/{uid}")
    def origins(uid: str):
        return db.origins(uid)

    @app.post("/api/plan")
    def preview(req: Research):
        if not req.question.strip():
            raise HTTPException(422, "请输入研究问题")
        if req.model and (demo or not model_ready()):
            raise HTTPException(400, "模型未启用")
        if req.model:
            try:
                return plan_for(req.question, True, req.days)
            except Exception:
                raise HTTPException(502, "模型规划失败，请关闭模型增强后重试") from None
        return plan_for(req.question, days=req.days)

    @app.post("/api/repositories")
    def inspect(body: Inspection):
        if demo and body.online:
            raise HTTPException(403, "演示模式不可联网")
        if not engine.lock.acquire(blocking=False):
            raise HTTPException(409, "采集任务执行中，请稍后核验")
        try:
            return inspect_items(db, body.ids, online=body.online, demo=demo)
        finally:
            engine.lock.release()

    @app.get("/api/history/{uid}")
    def history(uid: str):
        return db.observe(uid)

    @app.put("/api/saved/{uid}")
    def save(uid: str, bookmark: Bookmark):
        if not db.favorite(uid, bookmark.saved):
            raise HTTPException(404, "未找到记录")
        return bookmark

    @app.post("/api/collect", status_code=202)
    def submit(job: Job):
        if demo:
            raise HTTPException(403, "离线模式不进行采集")
        engine.start(job)
        return {"accepted": True}

    @app.post("/api/research")
    def investigate(req: Research):
        if not req.question.strip():
            raise HTTPException(422, "请输入研究问题")
        if req.model and (demo or not model_ready()):
            raise HTTPException(400, "模型未启用")
        if req.online and demo:
            raise HTTPException(400, "离线模式不可补采")

        def stream():
            for event in research(
                db,
                req.question.strip(),
                req.days,
                engine.supplement if req.online else None,
                req.model,
                plan=req.plan,
            ):
                yield json.dumps(event, ensure_ascii=False) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    @app.get("/api/subscriptions")
    def list_subscriptions():
        return digests.subscriptions(db)

    @app.post("/api/subscriptions")
    def save_subscription(body: Subscription):
        return {"id": digests.subscribe(db, body.title.strip(), body.plan)}

    @app.put("/api/subscriptions/{uid}")
    def toggle_subscription(uid: int, body: Bookmark):
        with db.db() as c:
            if not c.execute(
                "UPDATE subscriptions SET active=? WHERE id=?", (body.saved, uid)
            ).rowcount:
                raise HTTPException(404, "订阅不存在")
        return body

    @app.post("/api/digests/{uid}")
    def digest(uid: int, ending: date | None = None):
        result = digests.digest(db, uid, ending=ending)
        if result is None:
            raise HTTPException(404, "周报不存在或订阅已暂停")
        return result

    @app.get("/api/reports")
    def reports():
        return db.reports()

    @app.get("/api/reports/{uid}")
    def report(uid: int):
        row = db.reports(uid)
        if not row:
            raise HTTPException(404, "报告不存在")
        return dict(row, id=uid)

    app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
    return app
