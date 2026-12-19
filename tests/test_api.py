import asyncio
import json

import httpx

from radar.app import create_app


def test_offline_flow(tmp_path, monkeypatch):
    monkeypatch.setattr("radar.app.collect", lambda *a, **kw: (_ for _ in ()).throw(AssertionError()))
    app = create_app(tmp_path / "demo.db", demo=True, auto=True)

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as c:
            assert (await c.get("/")).status_code == 200
            assert (await c.get("/api/status")).json()["demo"]
            items = (await c.get("/api/feed")).json()["items"]
            assert len({x["source"] for x in items}) == 4
            assert 0 < sum("AI Agent" in x["tags"] for x in items) < len(items)
            saved = "/api/saved/" + items[0]["id"]
            assert (await c.put(saved, json={"saved": True})).status_code == 200
            assert (await c.get("/api/feed")).json()["saved"][0]["id"] == items[0]["id"]
            assert (
                await c.put(saved, json={"saved": False}, headers={"origin": "https://other.local"})
            ).status_code == 403
            assert (await c.put("/api/watch/AI Agent", json={"saved": True})).json()["AI Agent"] > 0
            assert (await c.post("/api/collect", json={})).status_code == 403
            assert (await c.post("/api/research", json={"question": " "})).status_code == 422
            for mode in ("online", "model"):
                assert (
                    await c.post("/api/research", json={"question": "RAG", mode: True})
                ).status_code == 400
            response = await c.post("/api/research", json={"question": "AI Agent"})
            events = [json.loads(s) for s in response.text.splitlines()]
            report = events[-1]["result"]
            assert len(events) > 4 and report["total"] > 0 and len(report["evidence"]) <= 8
            assert (await c.get("/api/reports/" + str(report["id"]))).json() == report

    asyncio.run(scenario())
