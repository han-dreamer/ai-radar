"""Single-user loopback application. One collector at a time, no credentials in the browser."""

import json
from pathlib import Path
from threading import Lock, Thread
from time import monotonic
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agent import model_ready, research
from .demo import seed
from .domain import SOURCES, TOPICS, today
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
    online: bool = False
    model: bool = False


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
        if monotonic() - self.recent.get(key, -1000) < 60:
            return dict(added=0, detail="相同任务一分钟内已执行，使用缓存")
        self.current = src
        result = collect(self.store, src, pages, keyword)
        self.recent[key] = monotonic()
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
        }

    @app.get("/api/feed")
    def feed():
        items = db.items(30)
        return {
            "items": items,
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
                db, req.question.strip(), req.days, engine.supplement if req.online else None, req.model
            ):
                yield json.dumps(event, ensure_ascii=False) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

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
