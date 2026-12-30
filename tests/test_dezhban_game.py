import pytest
import os
import asyncio
import aiohttp
from src.core.solo_runtime import SoloLiveRuntime
from src.web.server import TmaWebServer


def test_dezhban_game_static_delivery():
    """Test 1: Verify static delivery of web/index.html and game scripts with status 200."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18090)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                # 1. GET /
                async with session.get("http://127.0.0.1:18090/") as resp:
                    assert resp.status == 200
                    body = await resp.text()
                    assert "KAIROS-DEZHBAN" in body
                    assert "dezhban_engine.js" in body
                    assert "siege_controller.js" in body

                # 2. GET /static/dezhban_engine.js
                async with session.get("http://127.0.0.1:18090/static/dezhban_engine.js") as resp:
                    assert resp.status == 200
                    assert resp.headers.get("Content-Type") == "application/javascript"

                # 3. GET /static/siege_controller.js
                async with session.get("http://127.0.0.1:18090/static/siege_controller.js") as resp:
                    assert resp.status == 200
                    assert resp.headers.get("Content-Type") == "application/javascript"

                # 4. GET /static/three.min.js
                async with session.get("http://127.0.0.1:18090/static/three.min.js") as resp:
                    assert resp.status == 200
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_dezhban_client_bundle_footprint():
    """Test 2: Verify bundle footprint is lightweight (< 1.2 MB total client payload)."""
    web_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
    total_bytes = sum(
        os.path.getsize(os.path.join(web_dir, f))
        for f in os.listdir(web_dir)
        if os.path.isfile(os.path.join(web_dir, f))
    )
    total_mb = total_bytes / (1024 * 1024)
    print(f"Total Dezhban Game WebApp footprint: {total_mb:.2f} MB")
    assert total_mb < 1.2  # Strict mobile bundle limit


def test_dezhban_battle_state_telemetry():
    """Test 3: Verify /api/v1/hud/state returns accurate battle state."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18091)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get("http://127.0.0.1:18091/api/v1/hud/state") as resp:
                    assert resp.status == 200
                    data = await resp.json()
                    assert "wallet_balance" in data
                    assert data["wallet_balance"] == 100.00
                    assert "recent_whale_prints" in data
                    assert "oracle_dislocations" in data
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_dezhban_combat_action_handling():
    """Test 4: Verify /api/v1/hud/action accepts and processes game combat commands."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18092)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                # Combat action: toggle autopilot
                async with session.post(
                    "http://127.0.0.1:18092/api/v1/hud/action",
                    json={"action": "toggle_autopilot"},
                    headers={"X-Commander-Auth": "987654321"},
                ) as resp:
                    assert resp.status == 200
                    res = await resp.json()
                    assert res["status"] == "OK"
                    assert res["autopilot"] is True

                # Combat action: manual scan
                async with session.post(
                    "http://127.0.0.1:18092/api/v1/hud/action",
                    json={"action": "manual_scan"},
                    headers={"X-Commander-Auth": "987654321"},
                ) as resp:
                    assert resp.status == 200
                    res = await resp.json()
                    assert res["status"] == "OK"
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())
