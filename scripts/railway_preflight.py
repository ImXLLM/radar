#!/usr/bin/env python3
"""
RAILWAY PRE-FLIGHT SELF-CHECK (scripts/railway_preflight.py)
Executed at container startup on Railway PaaS before booting runtime:
1. Validates presence of COMMANDER_CHAT_ID and TELEGRAM_BOT_TOKEN.
2. Checks write access to /app/data mount point (persistent volume).
3. Executes a 3-second connectivity handshake with Telegram API and Arbitrum RPC.
"""

import asyncio
import os
import sys
import time
import aiohttp

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
COMMANDER_ID = os.getenv("COMMANDER_CHAT_ID", "").strip()
DATA_DIR = os.getenv("DATA_DIR", "/app/data" if os.path.exists("/app/data") else "./data")
RPC_URL = os.getenv("ARBITRUM_RPC_URL", "https://arbitrum.drpc.org").strip()


def check_env_vars() -> tuple[bool, str]:
    missing = []
    if not BOT_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not COMMANDER_ID:
        missing.append("COMMANDER_CHAT_ID")

    if missing:
        return False, f"MISSING IN RAILWAY UI: {', '.join(missing)}"
    return True, f"INJECTED (Commander: {COMMANDER_ID[:4]}...)"


def check_storage_mount() -> tuple[bool, str]:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        test_file = os.path.join(DATA_DIR, ".railway_test_write")
        with open(test_file, "w") as f:
            f.write(str(time.time()))
        os.remove(test_file)
        return True, f"MOUNT OK ({DATA_DIR})"
    except Exception as e:
        return False, f"STORAGE WRITE ERROR: {e}"


async def check_connectivity(session: aiohttp.ClientSession) -> tuple[bool, str]:
    # Test Arbitrum RPC
    rpc_ok = False
    try:
        p = {"jsonrpc": "2.0", "method": "eth_blockNumber", "params": [], "id": 1}
        async with session.post(RPC_URL, json=p, timeout=aiohttp.ClientTimeout(total=3)) as resp:
            rpc_ok = resp.status == 200
    except Exception:
        pass

    # Test Telegram API if token present
    tg_ok = False
    if BOT_TOKEN:
        try:
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/getMe"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=3)) as resp:
                tg_ok = resp.status == 200
        except Exception:
            pass
    else:
        tg_ok = True  # Mock allowed

    if rpc_ok and tg_ok:
        return True, "TELEGRAM & ARBITRUM REACHABLE"
    elif rpc_ok:
        return True, "ARBITRUM REACHABLE (Telegram in mock/unreachable)"
    return False, "NETWORK CONNECTIVITY DEGRADED"


async def main():
    print("\n" + "=" * 70)
    print("   🛰️ KAIROS-SOLO // RAILWAY CLOUD-NATIVE PRE-FLIGHT CHECK")
    print("=" * 70)

    env_ok, env_msg = check_env_vars()
    store_ok, store_msg = check_storage_mount()

    async with aiohttp.ClientSession() as session:
        conn_ok, conn_msg = await check_connectivity(session)

    print(f"Railway Environment Variables:  {'[PASS]' if env_ok else '[WARN]'} -> {env_msg}")
    print(f"Persistent Storage Volume:      {'[PASS]' if store_ok else '[FAIL]'} -> {store_msg}")
    print(f"Cloud Network Handshake:        {'[PASS]' if conn_ok else '[WARN]'} -> {conn_msg}")
    print("=" * 70)

    if store_ok:
        print("[OK] RAILWAY PRE-FLIGHT VERIFIED. PROCEEDING TO RUNTIME BOOT.\n")
        sys.exit(0)
    else:
        print("[!] CRITICAL PRE-FLIGHT FAILURE. CHECK VOLUME CONFIGURATION.\n")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
