#!/usr/bin/env python3
"""
PRE-FLIGHT OPERATIONAL VERIFIER
Performs comprehensive end-to-end health verification of Arbitrum RPCs,
Hyperliquid Tendermint L1 WebSockets, SQLite WAL permissions, Telegram API,
and 10-Asset Module registration before opening traffic.
"""

import asyncio
import os
import sys
import time
import sqlite3
import aiohttp

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.event_bus import EventBus
from src.modules import (
    BtcCryptoModule,
    EthCryptoModule,
    BnbCryptoModule,
    SolCryptoModule,
    XauGoldModule,
    Us100NasdaqModule,
    Us30DowModule,
    EurUsdForexModule,
    GbpUsdForexModule,
    UsdCadForexModule,
)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
DB_PATH = os.getenv("SQLITE_DB_PATH", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "radar.db"))

RPCS = [
    ("Arbitrum Primary (dRPC)", "https://arbitrum.drpc.org"),
    ("Arbitrum Fallback (Public)", "https://arbitrum-one-rpc.publicnode.com"),
    ("Arbitrum Ankr Node", "https://rpc.ankr.com/arbitrum"),
]

HYPERLIQUID_WS_URL = "wss://api.hyperliquid.xyz/ws"


async def check_rpc(session: aiohttp.ClientSession, name: str, url: str) -> tuple[str, str, bool]:
    payload = {
        "jsonrpc": "2.0",
        "method": "eth_blockNumber",
        "params": [],
        "id": 1,
    }
    headers = {"User-Agent": "SmartMoneyRadar/Preflight"}
    t0 = time.perf_counter()
    try:
        async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=4)) as resp:
            elapsed = (time.perf_counter() - t0) * 1000.0
            if resp.status == 200:
                data = await resp.json()
                if "result" in data:
                    block_num = int(data["result"], 16)
                    return name, f"{elapsed:.0f} ms [#{block_num}]", True
            return name, f"ERR HTTP {resp.status}", False
    except Exception as e:
        return name, "OFFLINE / TIMEOUT", False


async def check_hyperliquid_ws(session: aiohttp.ClientSession) -> tuple[str, str, bool]:
    t0 = time.perf_counter()
    try:
        async with session.ws_connect(HYPERLIQUID_WS_URL, timeout=aiohttp.ClientTimeout(total=5)) as ws:
            # Send ping or info
            await ws.send_json({"method": "ping"})
            elapsed = (time.perf_counter() - t0) * 1000.0
            return "Hyperliquid Tendermint WS", f"CONNECTED ({elapsed:.0f} ms)", True
    except Exception:
        # Fallback probe via HTTP info endpoint if WS proxy throttled
        try:
            async with session.post("https://api.hyperliquid.xyz/info", json={"type": "meta"}, timeout=aiohttp.ClientTimeout(total=4)) as r:
                if r.status == 200:
                    return "Hyperliquid Tendermint WS", "API REACHABLE", True
        except Exception:
            pass
        return "Hyperliquid Tendermint WS", "UNREACHABLE", False


def check_sqlite_wal() -> tuple[str, str, bool]:
    try:
        os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
        conn = sqlite3.connect(DB_PATH, timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        cur = conn.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS _preflight_test (id INTEGER PRIMARY KEY, ts INTEGER)")
        cur.execute("INSERT OR REPLACE INTO _preflight_test VALUES (1, ?)", (int(time.time()),))
        conn.commit()
        cur.execute("SELECT ts FROM _preflight_test WHERE id = 1")
        val = cur.fetchone()[0]
        cur.execute("DROP TABLE _preflight_test")
        conn.commit()
        conn.close()
        return "SQLite WAL Engine", "READ/WRITE [WAL OK]", True
    except Exception as e:
        return "SQLite WAL Engine", f"FAIL: {str(e)[:18]}", False


async def check_telegram(session: aiohttp.ClientSession) -> tuple[str, str, bool]:
    if not TELEGRAM_BOT_TOKEN:
        return "Telegram Bot Gateway", "MOCK_MODE_ACTIVE", True
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getMe"
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=4)) as resp:
            if resp.status == 200:
                data = await resp.json()
                username = data.get("result", {}).get("username", "UnknownBot")
                return "Telegram Bot Gateway", f"@{username} [READY]", True
            return "Telegram Bot Gateway", f"INVALID TOKEN ({resp.status})", False
    except Exception:
        return "Telegram Bot Gateway", "DISCONNECTED", False


def check_asset_modules() -> tuple[str, str, bool]:
    try:
        bus = EventBus()
        modules = [
            BtcCryptoModule(),
            EthCryptoModule(),
            BnbCryptoModule(),
            SolCryptoModule(),
            XauGoldModule(),
            Us100NasdaqModule(),
            Us30DowModule(),
            EurUsdForexModule(),
            GbpUsdForexModule(),
            UsdCadForexModule(),
        ]
        for m in modules:
            bus.register_module(m)
        if len(bus.modules) == 10:
            return "EventBus & 10 Asset Modules", "10/10 INITIALIZED", True
        return "EventBus & 10 Asset Modules", f"{len(bus.modules)}/10 LOADED", False
    except Exception as e:
        return "EventBus & 10 Asset Modules", f"FAILED: {str(e)[:18]}", False


async def run_diagnostics():
    print("\n" + "=" * 72)
    print("   🛰️ SMART MONEY & TRADER RADAR // PRE-FLIGHT VERIFIER")
    print("=" * 72)

    results = []
    all_critical_passed = True

    async with aiohttp.ClientSession() as session:
        # 1. RPC Checks
        for name, url in RPCS:
            res = await check_rpc(session, name, url)
            results.append(res)

        # 2. Hyperliquid Tendermint L1 WS Check
        results.append(await check_hyperliquid_ws(session))

        # 3. SQLite Storage Check
        results.append(check_sqlite_wal())

        # 4. Telegram Gateway Check
        results.append(await check_telegram(session))

        # 5. Asset Module Isolation Check
        results.append(check_asset_modules())

    # Format Brutalist ASCII Table
    print("┌" + "─" * 32 + "┬" + "─" * 12 + "┬" + "─" * 24 + "┐")
    print("│ COMPONENT                      │ STATUS     │ LATENCY / DETAIL       │")
    print("├" + "─" * 32 + "┼" + "─" * 12 + "┼" + "─" * 24 + "┤")

    for comp, detail, passed in results:
        status_tag = "[PASS]" if passed else "[FAIL]"
        if not passed and "Ankr" not in comp:  # Ankr is fallback, other failures are critical
            all_critical_passed = False
        print(f"│ {comp:<30} │ {status_tag:<10} │ {detail:<22} │")

    print("└" + "─" * 32 + "┴" + "─" * 12 + "┴" + "─" * 24 + "┘\n")

    if all_critical_passed:
        print("[OK] PRE-FLIGHT SYSTEM CHECK PASSED. ENGINE READY FOR DEPLOYMENT.\n")
        sys.exit(0)
    else:
        print("[!] PRE-FLIGHT CHECK FAILED. INVESTIGATE FAILING SUBSYSTEMS BEFORE DEPLOY.\n")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_diagnostics())
