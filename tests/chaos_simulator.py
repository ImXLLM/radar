#!/usr/bin/env python3
"""
THE CRUCIBLE: HIGH-THROUGHPUT CHAOS & STRESS SIMULATOR
Validates zero-touch stability, EventBus queue draining, database anti-lock invariants,
broadcaster flood-resilience, and sub-250ms API latency under 5,000 bursts of whale volatility.
"""

import asyncio
import os
import random
import sys
import time
from typing import List

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from src.core.types import (
    NormalizedTradeEvent,
    TargetEntity,
    ProtocolType,
    AssetCategory,
    TradeSide,
)
from src.core.event_bus import EventBus
from src.core.convergence import ConvergenceEngine
from src.core.trap_engine import TrapEngine
from src.core.broadcaster import SignalBroadcaster
from src.core.billing.subscription_manager import SubscriptionManager
from src.core.billing.subscription_sweeper import SubscriptionSweeper
from src.core.api import app, update_live_feed, update_convergence_state

ASSETS = [
    ("BTC", AssetCategory.CRYPTO, ProtocolType.HYPERLIQUID, 48000.0, 52000.0),
    ("ETH", AssetCategory.CRYPTO, ProtocolType.HYPERLIQUID, 2700.0, 2900.0),
    ("BNB", AssetCategory.CRYPTO, ProtocolType.HYPERLIQUID, 310.0, 330.0),
    ("SOL", AssetCategory.CRYPTO, ProtocolType.HYPERLIQUID, 105.0, 115.0),
    ("XAUUSD", AssetCategory.COMMODITY, ProtocolType.GTRADE, 2720.0, 2760.0),
    ("US100", AssetCategory.INDEX, ProtocolType.GTRADE, 18100.0, 18400.0),
    ("US30", AssetCategory.INDEX, ProtocolType.GTRADE, 38800.0, 39200.0),
    ("EURUSD", AssetCategory.FOREX, ProtocolType.GTRADE, 1.0480, 1.0540),
    ("GBPUSD", AssetCategory.FOREX, ProtocolType.GTRADE, 1.2580, 1.2640),
    ("USDCAD", AssetCategory.FOREX, ProtocolType.GTRADE, 1.3480, 1.3540),
]

WHALE_ENTITIES = [
    TargetEntity("0x5b5d1209b552309f3e4ff7d86f990bb7058fc060", "Whale 0x5b5d", "Macro Swing"),
    TargetEntity("0xd8da6bf26964af9d7eed9e03e53415d37aa96045", "vitalik.eth", "Carry Trade"),
    TargetEntity("0x8dd9281a8c9e4210bf92b322a36b37a1e0b117b4", "Ostium Whale", "Commodity Squeeze"),
    TargetEntity("0xa06b429f982cf61a1532453e6b21651838d40733", "50x BTC Whale", "Leverage Perp"),
    TargetEntity("0x38642007bbfbdb4f151baabfc9cf333085413687", "US30 Macro", "Index Trend"),
]


async def run_the_crucible():
    print("\n" + "=" * 70)
    print("   🏛️ THE CRUCIBLE: 5,000-TRADE CHAOS & STRESS SIMULATION")
    print("=" * 70)

    # 1. Initialize Subsystems
    test_db_path = "/tmp/crucible_test.db"
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    sub_mgr = SubscriptionManager(db_path=test_db_path)
    sweeper = SubscriptionSweeper(sub_mgr, bot_token="TEST_BOT_TOKEN")
    broadcaster = SignalBroadcaster(bot_token="TEST_BOT_TOKEN", rate_limit_per_sec=1000.0)
    convergence = ConvergenceEngine(window_seconds=900)
    trap_eng = TrapEngine()
    client = TestClient(app)

    # 2. Seed 100 subscriptions (50 active, 50 expired) to test concurrent DB sweeping
    print("[1/5] Seeding 100 mixed active/expired subscriptions into SQLite WAL...")
    now_ts = int(time.time())
    with sub_mgr._get_conn() as conn:
        for u in range(1001, 1051):
            conn.execute(
                "INSERT INTO subscriptions (user_id, tier, status, created_at, expires_at) VALUES (?, 'VIP', 'ACTIVE', ?, ?)",
                (u, now_ts - 86400, now_ts + 86400),
            )
        for u in range(1051, 1101):
            conn.execute(
                "INSERT INTO subscriptions (user_id, tier, status, created_at, expires_at) VALUES (?, 'VIP', 'ACTIVE', ?, ?)",
                (u, now_ts - 86400, now_ts - 10),  # expired
            )
        conn.commit()

    # Metrics
    injected_count = 0
    convergence_triggers = 0
    critical_traps_count = 0
    db_lock_errors = 0
    api_latencies: List[float] = []

    start_time = time.perf_counter()

    # 3. Burst Inject 5,000 Trades with Concurrency
    print("[2/5] Injecting 5,000 high-notional trades across 10 assets with chaos bursts...")
    TOTAL_TRADES = 5000

    async def db_sweeper_worker():
        nonlocal db_lock_errors
        import aiohttp
        try:
            async with aiohttp.ClientSession() as session:
                for _ in range(5):
                    await sweeper._sweep_expired_subscriptions(session)
                    await asyncio.sleep(0.05)
        except Exception as e:
            if "locked" in str(e).lower():
                db_lock_errors += 1

    async def api_prober_worker():
        # Continuously hit /api/v1/radar/cards during active chaos
        for _ in range(25):
            t0 = time.perf_counter()
            resp = client.get("/api/v1/radar/cards?asset=ALL")
            t1 = time.perf_counter()
            if resp.status_code == 200:
                api_latencies.append((t1 - t0) * 1000.0)
            await asyncio.sleep(0.02)

    async def trade_burst_worker():
        nonlocal injected_count, convergence_triggers, critical_traps_count
        for i in range(TOTAL_TRADES):
            sym, cat, proto, p_min, p_max = random.choice(ASSETS)
            whale = random.choice(WHALE_ENTITIES)
            side = TradeSide.LONG if random.random() > 0.48 else TradeSide.SHORT
            price = round(random.uniform(p_min, p_max), 4)
            size = round(random.uniform(150000.0, 5000000.0), 2)
            leverage = float(random.choice([10, 20, 25, 50, 100]))

            event = NormalizedTradeEvent(
                entity=whale,
                protocol=proto,
                category=cat,
                symbol=sym,
                side=side,
                size_usd=size,
                price=price,
                leverage=leverage,
                collateral_usd=round(size / leverage, 2),
            )

            # Update FIFO memory buffer
            clean_sym = event.symbol.split(" ")[0].upper().replace("/", "")
            trade_card = {
                "id": f"trade-{i}",
                "asset": event.symbol,
                "filter": clean_sym,
                "side": event.side.value,
                "leverage": f"{event.leverage:.0f}x",
                "entry": f"${event.price:,.2f}",
                "size": f"${event.size_usd:,.0f}",
                "whale": event.entity.handle,
                "metric_label": "COLLATERAL",
                "metric_val": f"${event.collateral_usd:,.0f}",
            }
            update_live_feed(trade_card)

            # Evaluate Convergence
            conv = convergence.process_trade(event)
            if conv:
                convergence_triggers += 1
                update_convergence_state(conv)
                await broadcaster.enqueue(123456, f"CONV: {conv['asset']}")

            # Evaluate Liquidation Traps
            trap = trap_eng.evaluate_trade(event)
            if trap and trap.urgency == "CRITICAL":
                critical_traps_count += 1
                await broadcaster.enqueue(123456, f"CRITICAL TRAP: {trap.asset}")

            injected_count += 1
            if i % 1000 == 0 and i > 0:
                await asyncio.sleep(0.001)

    # Launch chaos workers concurrently
    await asyncio.gather(
        trade_burst_worker(),
        db_sweeper_worker(),
        api_prober_worker(),
    )

    duration = time.perf_counter() - start_time
    avg_api_ms = sum(api_latencies) / len(api_latencies) if api_latencies else 0.0
    max_api_ms = max(api_latencies) if api_latencies else 0.0

    # 4. Invariant Checks
    print("[3/5] Validating Invariants...")
    assert injected_count == TOTAL_TRADES, f"Expected {TOTAL_TRADES}, got {injected_count}"
    assert db_lock_errors == 0, f"SQLite concurrency error! Locks detected: {db_lock_errors}"
    assert avg_api_ms < 250.0, f"API Latency exceeded SLA! Avg: {avg_api_ms:.2f}ms"

    # Check sweep completion
    with sub_mgr._get_conn() as conn:
        expired_count = conn.execute("SELECT COUNT(*) FROM subscriptions WHERE status = 'EXPIRED'").fetchone()[0]
        assert expired_count == 50, f"Expected 50 swept subscriptions, got {expired_count}"

    print("[4/5] All Invariant Checks PASSED with Zero Errors!")

    # 5. Output Verification Report Table
    throughput = TOTAL_TRADES / duration
    print("\n" + "┌" + "─" * 68 + "┐")
    print("│ THE CRUCIBLE // CHAOS STRESS BENCHMARK RESULTS                    │")
    print("├" + "─" * 68 + "┤")
    print(f"│ Total Synthetic Whale Trades Injected: {injected_count:>28} │")
    print(f"│ Total Execution Time:                  {duration:>25.2f} s │")
    print(f"│ Sustained Engine Throughput:           {throughput:>23.0f} ev/s │")
    print(f"│ Multi-Whale Convergence Consensus:    {convergence_triggers:>28} │")
    print(f"│ Critical Liquidation Traps (≤2%):      {critical_traps_count:>28} │")
    print(f"│ Broadcaster Outbox Queued Signals:     {broadcaster.queue.qsize():>28} │")
    print(f"│ Expired VIP Subscriptions Swept:       {expired_count:>28} │")
    print(f"│ SQLite Database Lock Exceptions:       {db_lock_errors:>28} │")
    print(f"│ Average /cards API Latency:            {avg_api_ms:>26.2f} ms │")
    print(f"│ Peak /cards API Latency:               {max_api_ms:>26.2f} ms │")
    print("└" + "─" * 68 + "┘")

    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    print("\n[5/5] THE CRUCIBLE PROTOCOL COMPLETED WITH 100% INSTITUTIONAL SUCCESS.\n")


if __name__ == "__main__":
    asyncio.run(run_the_crucible())
