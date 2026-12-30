import pytest
import os
import time
import sqlite3
import asyncio
import aiohttp
from src.core.solo_runtime import SoloLiveRuntime
from src.core.circuit_breaker import HardDrawdownSentinel, HARD_EQUITY_FLOOR_USD
from src.core.heartbeat_watchdog import HeartbeatWatchdog
from src.ledger.precise_math import PreciseMath
from src.web.server import TmaWebServer
from src.reporting.daily_dossier import DailyDossierDispatcher


def test_hard_drawdown_sentinel_triggers_liquidation(tmp_path):
    """Test 1: Verify Hard Drawdown Sentinel triggers emergency liquidation when simulated equity drops to $69.90."""
    import uuid
    test_db = str(tmp_path / "test_sentinel.db")
    from src.ledger.vault import VirtualMarginLedger, PositionTracker, ExecutionGateway
    ledger = VirtualMarginLedger(db_path=test_db)
    tracker = PositionTracker(db_path=test_db)
    gateway = ExecutionGateway(ledger, tracker)
    runtime = SoloLiveRuntime(ledger=ledger, tracker=tracker, gateway=gateway)
    runtime.autopilot = True

    # Open a virtual position
    pos = runtime.gateway.open_virtual_position(
        position_id=f"test-pos-{uuid.uuid4().hex[:8]}",
        symbol="BTCUSD",
        side="LONG",
        entry_price=95000.0,
        margin=10.0,
        leverage=20.0,
    )
    assert pos is not None
    assert len(runtime.tracker.get_open_positions()) == 1

    alerts = []
    sentinel = HardDrawdownSentinel(
        floor_usd=HARD_EQUITY_FLOOR_USD,
        alert_callback=lambda msg: alerts.append(msg),
    )

    # Normal equity $100.00 -> Should not trip
    tripped = sentinel.evaluate_equity(100.00, runtime)
    assert tripped is False
    assert runtime.autopilot is True

    # Equity breaches floor down to $69.90 -> Must trip, close all positions, disarm Autopilot
    tripped = sentinel.evaluate_equity(69.90, runtime)
    assert tripped is True
    assert runtime.autopilot is False
    assert len(runtime.tracker.get_open_positions()) == 0
    assert len(alerts) == 1
    assert "HARD DRAWDOWN FLOOR" in alerts[0]
    assert sentinel.can_open_position() is False


def test_heartbeat_watchdog_timeout_and_stasis():
    """Test 2: Verify Heartbeat Watchdog disarms autopilot and generates siren alert when tick latency > 60s."""
    runtime = SoloLiveRuntime()
    runtime.autopilot = True

    alerts = []
    watchdog = HeartbeatWatchdog(
        timeout_seconds=60.0,
        alert_callback=lambda msg: alerts.append(msg),
    )

    # Fresh ticks -> No stasis
    watchdog.record_hyperliquid_tick()
    watchdog.record_arbitrum_rpc_tick()
    status = watchdog.evaluate(runtime)
    assert status["in_stasis"] is False
    assert runtime.autopilot is True

    # Simulate 65s silence on Hyperliquid feed
    watchdog.last_hyperliquid_tick = time.time() - 65.0
    status = watchdog.evaluate(runtime)
    assert status["in_stasis"] is True
    assert status["hl_stale"] is True
    assert runtime.autopilot is False  # Fail-closed disarm
    assert len(alerts) == 1
    assert "FEED HEARTBEAT TIMEOUT" in alerts[0]

    # Simulate recovery
    watchdog.record_hyperliquid_tick()
    assert watchdog.in_stasis is False
    assert len(alerts) == 2
    assert "FEEDS RECOVERED" in alerts[1]


def test_dynamic_risk_settings_api_and_runtime():
    """Test 3: Verify dynamic risk updates via /api/v1/hud/settings."""
    runtime = SoloLiveRuntime()
    server = TmaWebServer(runtime=runtime, commander_chat_id="987654321", host="127.0.0.1", port=18085)

    async def run_test():
        task = asyncio.create_task(server.start())
        await asyncio.sleep(0.1)
        try:
            async with aiohttp.ClientSession() as session:
                # Update settings to $15 margin and 50x leverage
                async with session.post(
                    "http://127.0.0.1:18085/api/v1/hud/settings",
                    json={"risk_margin_usd": 15.0, "risk_leverage": 50.0},
                    headers={"X-Commander-Auth": "987654321"},
                ) as resp:
                    assert resp.status == 200
                    data = await resp.json()
                    assert data["status"] == "OK"
                    assert data["risk_margin_usd"] == 15.0
                    assert data["risk_leverage"] == 50.0

                # Verify runtime updated
                assert runtime.risk_margin_usd == 15.0
                assert runtime.risk_leverage == 50.0
                assert runtime.gateway.default_margin == 15.0
                assert runtime.gateway.default_leverage == 50.0
        finally:
            await server.stop()
            task.cancel()

    asyncio.run(run_test())


def test_spec9b_slippage_tolerance_gate(tmp_path):
    """Test 4: Verify Slippage Gate rejects orders with > 0.15% price divergence."""
    import uuid
    test_db = str(tmp_path / "test_slip.db")
    from src.ledger.vault import VirtualMarginLedger, PositionTracker, ExecutionGateway
    ledger = VirtualMarginLedger(db_path=test_db)
    tracker = PositionTracker(db_path=test_db)
    gateway = ExecutionGateway(ledger, tracker)
    runtime = SoloLiveRuntime(ledger=ledger, tracker=tracker, gateway=gateway)

    # 1. Tolerable slip: Signal $1000.00, Execution $1001.00 (10 bps = 0.10% <= 15 bps) -> PASS
    pos_pass = runtime.gateway.open_virtual_position_with_slippage_check(
        position_id=f"slip-pass-{uuid.uuid4().hex[:8]}",
        symbol="ETHUSD",
        side="LONG",
        signal_price=1000.00,
        execution_price=1001.00,
        margin=10.0,
        leverage=20.0,
        max_slippage_bps=15,
    )
    assert pos_pass is not None
    assert pos_pass.entry_price == 1001.00

    # 2. Intolerable slip: Signal $1000.00, Execution $1003.00 (30 bps = 0.30% > 15 bps) -> REJECT
    pos_reject = runtime.gateway.open_virtual_position_with_slippage_check(
        position_id=f"slip-reject-{uuid.uuid4().hex[:8]}",
        symbol="ETHUSD",
        side="LONG",
        signal_price=1000.00,
        execution_price=1003.00,
        margin=10.0,
        leverage=20.0,
        max_slippage_bps=15,
    )
    assert pos_reject is None


def test_nightly_db_teleport_serialization(tmp_path):
    """Test 5: Verify Nightly Database Teleport serializes and validates the SQLite snapshot."""
    test_db = str(tmp_path / "test_teleport.db")
    conn = sqlite3.connect(test_db)
    conn.execute("CREATE TABLE test_data (id INT, val TEXT)")
    conn.execute("INSERT INTO test_data VALUES (1, 'KAIROS_SOVEREIGN')")
    conn.commit()
    conn.close()

    runtime = SoloLiveRuntime()
    runtime.ledger.db_path = test_db

    dispatcher = DailyDossierDispatcher(
        bot_token="MOCK_TOKEN",
        commander_chat_id="987654321",
        ledger=runtime.ledger,
        tracker=runtime.tracker,
    )

    db_bytes = dispatcher.generate_db_backup_bytes()
    assert db_bytes is not None
    assert len(db_bytes) > 0
    decoded = db_bytes.decode("utf-8")
    assert "KAIROS_SOVEREIGN" in decoded
    assert "CREATE TABLE" in decoded
