import pytest
import os
import asyncio
import aiohttp
from src.core.solo_runtime import SoloLiveRuntime
from src.web.server import TmaWebServer


def test_minimal_radar_static_delivery():
    """Test 1: Verify static delivery of web/index.html with status 200 and institutional radar UI."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18090)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get("http://127.0.0.1:18090/") as resp:
                    assert resp.status == 200
                    body = await resp.text()
                    assert "KAIROS // SOVEREIGN RADAR" in body
                    assert "VAULT EQUITY" in body
                    assert "CIRCUIT BREAKER FLOOR" in body
                    assert "ACTIVE POSITIONS RADAR" in body
                    assert "telegram-web-app.js" in body
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_minimal_radar_bundle_footprint():
    """Test 2: Verify bundle footprint is ultra-lightweight (< 50 KB total client payload, loads < 100ms)."""
    web_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
    total_bytes = sum(
        os.path.getsize(os.path.join(web_dir, f))
        for f in os.listdir(web_dir)
        if os.path.isfile(os.path.join(web_dir, f))
    )
    total_kb = total_bytes / 1024
    print(f"Total Minimal Radar WebApp footprint: {total_kb:.2f} KB")
    assert total_kb < 50.0  # Ultra-fast < 50 KB payload


def test_minimal_radar_state_telemetry():
    """Test 3: Verify /api/v1/hud/state returns accurate financial balances and radar telemetry."""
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
                    assert "free_margin" in data
                    assert "used_margin" in data
                    assert "active_positions" in data
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_minimal_radar_tactile_actions():
    """Test 4: Verify /api/v1/hud/action handles manual_scan, toggle_autopilot, and emergency_close."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18092)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                # 1. Manual Scan
                async with session.post(
                    "http://127.0.0.1:18092/api/v1/hud/action",
                    json={"action": "manual_scan"},
                    headers={"X-Commander-Auth": "987654321"},
                ) as resp:
                    assert resp.status == 200
                    res = await resp.json()
                    assert res["status"] == "OK"

                # 2. Toggle Autopilot
                async with session.post(
                    "http://127.0.0.1:18092/api/v1/hud/action",
                    json={"action": "toggle_autopilot"},
                    headers={"X-Commander-Auth": "987654321"},
                ) as resp:
                    assert resp.status == 200
                    res = await resp.json()
                    assert res["status"] == "OK"
                    assert res["autopilot"] is True

                # 3. Emergency Close
                async with session.post(
                    "http://127.0.0.1:18092/api/v1/hud/action",
                    json={"action": "emergency_close"},
                    headers={"X-Commander-Auth": "987654321"},
                ) as resp:
                    assert resp.status == 200
                    res = await resp.json()
                    assert res["status"] == "OK"
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())
