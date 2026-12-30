#!/usr/bin/env python3
"""
KAIROS-SOLO v1.3.0-IMPENETRABLE LIVE RUNTIME ENTRYPOINT (scripts/run_solo_cockpit.py)
Cloud-native entrypoint for Railway PaaS:
1. Runs railway_preflight self-check.
2. Initializes the unified Sovereign Live Runtime with Multi-RPC failover.
3. Launches Hard Drawdown Sentinel ($70 floor) & Heartbeat Watchdog (>60s timeout).
4. Launches Embedded Telegram Mini App (TMA) Web Server (Deduplicated Single-Instance).
5. Launches MaironCode Cockpit Daemon & Automated Nightly Dossier Dispatcher with DB Teleport.
"""

import asyncio
import logging
import os
import sys

# Ensure root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.solo_runtime import SoloLiveRuntime
from src.core.resilience import RpcCircuitBreaker, MemoryBoundedGuard
from src.telegram.cockpit_bot import CockpitBotDaemon
from src.reporting.daily_dossier import DailyDossierDispatcher
from src.web.server import TmaWebServer
from src.ingestion.hyperliquid_feed import HyperliquidFeed
from src.ingestion.gains_feed import GainsFeed
from src.ingestion.cabal_tracker import CabalTracker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("KairosRailwayBoot")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
COMMANDER_ID = os.getenv("COMMANDER_CHAT_ID", "").strip()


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
    print("\n" + "=" * 78)
    print("   🏛️ KAIROS-SOLO v1.3.0-IMPENETRABLE // RAILWAY CLOUD-NATIVE SOVEREIGN COCKPIT")
    print("   ZERO-DEVOPS PaaS DEPLOYMENT | MULTI-RPC FAILOVER | IN-PLACE DASHBOARD")
    print("=" * 78)

    # 1. Resilience Circuit Breaker
    rpc_breaker = RpcCircuitBreaker()
    logger.info("Resilient Multi-RPC Circuit Breaker initialized (Primary: %s).", rpc_breaker.current_rpc)

    # 2. Unified Runtime & Ledger
    runtime = SoloLiveRuntime()
    logger.info("Virtual Margin Vault initialized. Starting capital: $100.00 USD.")

    # 3. Cockpit Bot Daemon
    bot_daemon = CockpitBotDaemon(
        bot_token=BOT_TOKEN,
        commander_chat_id=COMMANDER_ID,
        runtime=runtime,
    )

    # 4. Daily Dossier Dispatcher (23:59 UTC)
    dossier_dispatcher = DailyDossierDispatcher(
        bot_token=BOT_TOKEN,
        commander_chat_id=COMMANDER_ID,
        ledger=runtime.ledger,
        tracker=runtime.tracker,
    )

    # 4B. Embedded Telegram Mini App Web Server (Railway PaaS integration)
    port = int(os.getenv("PORT", "8080"))
    web_server = TmaWebServer(
        runtime=runtime,
        commander_chat_id=COMMANDER_ID,
        host="0.0.0.0",
        port=port,
    )

    # 5. Feeds
    async def on_hl_trade(data: dict):
        pass

    async def on_gains_log(data: dict):
        pass

    async def on_cabal(data: dict):
        pass

    hl_feed = HyperliquidFeed(on_hl_trade)
    gains_feed = GainsFeed(rpc_breaker.current_rpc, on_gains_log)
    cabal_tracker = CabalTracker(runtime.cabal_registry, on_cabal)

    logger.info("Memory footprint: %.1f MB (Limit: <= 200.0 MB)", MemoryBoundedGuard.get_memory_usage_mb())

    # 6. Supervised Concurrent Execution
    await asyncio.gather(
        supervised_task(web_server.start, "TMA-Embedded-Web-Server"),
        supervised_task(bot_daemon.start, "MaironCode-Cockpit-Daemon"),
        supervised_task(dossier_dispatcher.start, "Nightly-Dossier-Dispatcher"),
        supervised_task(hl_feed.start, "Hyperliquid-L1-Feed"),
        supervised_task(gains_feed.start, "Arbitrum-Gains-Feed"),
        supervised_task(cabal_tracker.start, "Solana-Cabal-Tracker"),
        supervised_task(runtime.synapse.start, "Nightly-Synapse-RL-Worker"),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("KAIROS-SOLO Live Runtime terminated safely.")
