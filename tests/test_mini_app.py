import pytest
import asyncio
import aiohttp
from aiohttp import web
from src.core.solo_runtime import SoloLiveRuntime
from src.web.server import TmaWebServer


def test_mini_app_server_boot_and_routes(tmp_path):
    """Test 1: Verify src/web/server.py boots and responds with status 200 on / and /app."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18080)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)  # Allow server to bind
        try:
            async with aiohttp.ClientSession() as session:
                # Test GET /
                async with session.get("http://127.0.0.1:18080/") as resp:
                    assert resp.status == 200
                    body = await resp.text()
                    assert "KAIROS // SOVEREIGN RADAR HUD" in body
                    assert "telegram-web-app.js" in body

                # Test GET /app
                async with session.get("http://127.0.0.1:18080/app") as resp:
                    assert resp.status == 200
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_mini_app_hud_state_serialization():
    """Test 2: Verify /api/v1/hud/state serializes current Virtual Ledger balances and positions correctly."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18081)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get("http://127.0.0.1:18081/api/v1/hud/state") as resp:
                    assert resp.status == 200
                    data = await resp.json()
                    assert "wallet_balance" in data
                    assert data["wallet_balance"] == 100.00
                    assert "equity" in data
                    assert data["autopilot"] is False
                    assert "recent_whale_prints" in data
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_mini_app_commander_auth_guard():
    """Test 3: Verify Commander authentication guard rejects unauthorized mutation POST requests."""
    runtime = SoloLiveRuntime()
    commander_id = "987654321"
    server = TmaWebServer(runtime=runtime, commander_chat_id=commander_id, host="127.0.0.1", port=18082)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                # 1. Unauthorized request without header -> 403 Forbidden
                async with session.post(
                    "http://127.0.0.1:18082/api/v1/hud/action",
                    json={"action": "toggle_autopilot"},
                ) as resp:
                    assert resp.status == 403
                    body = await resp.json()
                    assert body["status"] == "REJECTED"

                # 2. Authorized request with X-Commander-Auth -> 200 OK
                async with session.post(
                    "http://127.0.0.1:18082/api/v1/hud/action",
                    json={"action": "toggle_autopilot"},
                    headers={"X-Commander-Auth": commander_id},
                ) as resp:
                    assert resp.status == 200
                    body = await resp.json()
                    assert body["status"] == "OK"
                    assert body["autopilot"] is True
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_mini_app_static_asset_delivery():
    """Test 4: Verify static asset delivery (style.css and app.js)."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18083)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                # GET /static/style.css
                async with session.get("http://127.0.0.1:18083/static/style.css") as resp:
                    assert resp.status == 200
                    assert resp.headers.get("Content-Type") == "text/css"
                    css = await resp.text()
                    assert "--bg-obsidian" in css

                # GET /static/app.js
                async with session.get("http://127.0.0.1:18083/static/app.js") as resp:
                    assert resp.status == 200
                    assert resp.headers.get("Content-Type") == "application/javascript"
                    js = await resp.text()
                    assert "Telegram.WebApp" in js
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())
