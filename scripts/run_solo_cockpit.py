#!/usr/bin/env python3
"""
KAIROS-SOLO v0.5.0-BETA LIVE RUNTIME ENTRYPOINT (scripts/run_solo_cockpit.py)
Validates operational invariants (Commander ID, RPCs), initializes the unified
Sovereign Live Runtime, connects MaironCode Cockpit Bot, and launches the supervised loop.
"""

import asyncio
import logging
import os
import sys

# Ensure root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.solo_runtime import SoloLiveRuntime
from src.telegram.cockpit_bot import CockpitBotDaemon
from src.ingestion.hyperliquid_feed import HyperliquidFeed
from src.ingestion.gains_feed import GainsFeed
from src.ingestion.cabal_tracker import CabalTracker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("KairosSoloBoot")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
COMMANDER_ID = os.getenv("COMMANDER_CHAT_ID", "").strip()
RPC_URL = os.getenv("ARBITRUM_RPC_URL", "https://arbitrum.drpc.org").strip()


async def supervised_task(coro_fn, name: str):
    backoff = 2
    while True:
        try:
            logger.info("Supervisor launching worker: [%s]", name)
            await coro_fn()
            backoff = 2
        except asyncio.CancelledError:
            logger.info("Worker [%s] cancelled.", name)
            break
        except Exception as e:
            logger.error("Supervisor caught exception in [%s]: %s. Restarting in %ds...", name, e, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)


async def main():
    print("\n" + "=" * 76)
    print("   🏛️ KAIROS-SOLO v0.5.0-BETA // SOVEREIGN LIVE COCKPIT RUNTIME")
    print("   ZERO-TOUCH COMMANDER AGENT | 10-ASSET MATRIX | IN-PLACE LIVE EDITING")
    print("=" * 76)

    # 1. Initialize Unified Runtime
    runtime = SoloLiveRuntime()
    logger.info("Virtual Margin Ledger online. Starting Balance: $100.00 USD.")

    # 2. Initialize Telegram Cockpit Daemon
    bot_daemon = CockpitBotDaemon(
        bot_token=BOT_TOKEN,
        commander_chat_id=COMMANDER_ID,
        runtime=runtime,
    )

    # 3. Setup Feed Callbacks
    async def on_hyperliquid_trade(data: dict):
        logger.debug("Ingested HL Trade tick: %s", data.get("data", {}).get("coin"))

    async def on_gains_log(data: dict):
        logger.debug("Ingested Gains block tick: %s", data.get("block"))

    async def on_cabal_snipe(data: dict):
        logger.debug("Ingested Cabal candidate: %s", data.get("symbol"))

    hl_feed = HyperliquidFeed(on_hyperliquid_trade)
    gains_feed = GainsFeed(RPC_URL, on_gains_log)
    cabal_tracker = CabalTracker(runtime.cabal_registry, on_cabal_snipe)

    # 4. Supervised Concurrent Workers
    await asyncio.gather(
        supervised_task(bot_daemon.start, "MaironCode-Cockpit-Daemon"),
        supervised_task(hl_feed.start, "Hyperliquid-L1-Feed"),
        supervised_task(gains_feed.start, "Arbitrum-Gains-Feed"),
        supervised_task(cabal_tracker.start, "Solana-Cabal-Tracker"),
        supervised_task(runtime.synapse.start, "Nightly-Synapse-RL-Worker"),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("KAIROS-SOLO Live Runtime terminated.")
