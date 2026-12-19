import argparse
import time
from threading import Thread

import uvicorn

from .app import ROOT, Job, create_app
from .domain import SOURCES
from .sources import collect
from .storage import Store


def main():
    p = argparse.ArgumentParser(description="AI Radar · 本地 AI 情报站")
    p.add_argument("action", nargs="?", choices=["serve", "collect"], default="serve")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--demo", action="store_true", help="离线演示，使用独立的模拟数据库")
    p.add_argument("--no-auto", action="store_true", help="空库启动时不联网")
    p.add_argument("--interval", type=int, default=0, help="服务运行期间自动采集间隔，分钟，最小 30")
    p.add_argument("--source", choices=["all", *SOURCES], default="all")
    p.add_argument("--pages", type=int, choices=range(1, 23), default=2, help="论文回溯页数")
    args = p.parse_args()
    if args.action == "collect":
        if args.demo:
            p.error("离线模式不能采集")
        store = Store(ROOT / "data" / "radar.db")
        failed = False
        for source in SOURCES if args.source == "all" else [args.source]:
            result = collect(store, source, args.pages)
            print(result, flush=True)
            failed |= result["status"] != "ok"
        raise SystemExit(int(failed))
    if args.interval and (args.interval < 30 or args.demo):
        p.error("定时采集仅用于在线模式，至少间隔 30 分钟")
    app = create_app(demo=args.demo, auto=not args.no_auto)
    if args.interval:

        def timer():
            while True:
                time.sleep(args.interval * 60)
                app.state.engine.start(Job(), scheduled=True)

        Thread(target=timer, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
