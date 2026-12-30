import asyncio
import logging
import os
import sys
import aiohttp
import uvicorn

from src.core.dispatcher import UniversalDispatcher
from src.core.event_bus import EventBus
from src.core.convergence import ConvergenceEngine
from src.core.trap_engine import TrapEngine
from src.core.broadcaster import SignalBroadcaster
from src.core.rpc_sentinel import RpcSentinel
from src.core.wallet_registry import WalletRegistry
from src.core.ai_context import TacticalContextBuilder
from src.core.ai_copilot import TacticalAiCopilot

# KAIROS-SOLO Paper Execution & Sovereign Agent Modules
from src.modules.paper_execution import (
    VirtualMarginLedger,
    PositionTracker,
    ExecutionGateway,
)
from src.agent.commander_bot import CommanderAgentBot

from src.core.api import (
    app,
    broadcast_market_event,
    update_live_feed,
    update_convergence_state,
    trap_engine,
    wallet_registry,
    ai_copilot,
)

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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("KairosMain")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
COMMANDER_CHAT_ID = os.getenv("COMMANDER_CHAT_ID", os.getenv("TELEGRAM_CHAT_ID", "")).strip()
MINI_APP_URL = os.getenv("MINI_APP_URL", "https://t.me/MyRadarBot/app").strip()
PORT = int(os.getenv("PORT", "8000"))

ALL_MODULES = [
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
]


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


async def queue_consumer(
    bus: EventBus,
    dispatcher: UniversalDispatcher,
    convergence_engine: ConvergenceEngine,
    broadcaster: SignalBroadcaster,
    execution_gateway: ExecutionGateway,
    commander_agent: CommanderAgentBot,
):
    async with aiohttp.ClientSession() as session:
        while True:
            event = await bus.queue.get()
            try:
                clean_sym = event.symbol.split(" ")[0].upper().replace("/", "")

                # 1. Update Mark Price in Virtual Ledger
                execution_gateway.sync_mark_price(clean_sym, event.price)

                # 2. Process Whale Order into Execution Gateway (Autopilot / Mirroring)
                auto_pos = execution_gateway.process_whale_event(event)
                if auto_pos and COMMANDER_CHAT_ID:
                    await commander_agent._send_text(
                        session,
                        COMMANDER_CHAT_ID,
                        f"🤖 <b>AUTOPILOT EXECUTION TRIGGERED</b>\n• {auto_pos.symbol} {auto_pos.side} @ ${auto_pos.entry_price:,.2f}\n• Margin: ${auto_pos.margin_allocated:.2f} ({auto_pos.leverage:.0f}x)",
                    )

                # 3. Dynamic Whale Registry Ingestion for >= $250,000 USD
                if event.size_usd >= 250000.0:
                    wallet_registry.register_or_update(
                        address=event.entity.address,
                        handle=event.entity.handle,
                        asset=event.symbol,
                        category=event.category.value,
                        notional_usd=event.size_usd,
                        leverage=event.leverage,
                        protocol=event.protocol.value,
                    )

                # 4. Update Live Feed Trade Card (Screen 1)
                trade_card = {
                    "id": f"trade-{os.urandom(3).hex()}",
                    "asset": event.symbol,
                    "filter": clean_sym,
                    "side": event.side.value,
                    "leverage": f"{event.leverage:.0f}x",
                    "entry": f"${event.price:,.4f}" if event.price < 10 else f"${event.price:,.2f}",
                    "size": f"${event.size_usd:,.0f}",
                    "whale": event.entity.handle,
                    "metric_label": "COLLATERAL",
                    "metric_val": f"${event.collateral_usd:,.0f}" if event.collateral_usd else "CROSS",
                }
                update_live_feed(trade_card)
                await broadcast_market_event("TRADE_EXECUTION", trade_card)

                # 5. Emit Interactive Commander Signal Card if size >= $100,000
                if event.size_usd >= 100000.0 and COMMANDER_CHAT_ID:
                    await commander_agent.emit_whale_signal_card(session, event)

                # 6. Convergence Consensus Engine (Screen 2)
                conv_result = convergence_engine.process_trade(event)
                if conv_result:
                    update_convergence_state(conv_result)
                    await broadcast_market_event("CONVERGENCE_ALERT", conv_result)
                    await dispatcher.dispatch_convergence_alert(session, conv_result)

                # 7. Trap Radar (Screen 3)
                trap_target = trap_engine.evaluate_trade(event)
                if trap_target:
                    trap_data = {
                        "asset": trap_target.asset,
                        "whale_address": trap_target.whale_address,
                        "whale_handle": trap_target.whale_handle,
                        "side": trap_target.side,
                        "entry_price": trap_target.entry_price,
                        "mark_price": trap_target.mark_price,
                        "liquidation_price": trap_target.liquidation_price,
                        "leverage": trap_target.leverage,
                        "notional_usd": trap_target.notional_usd,
                        "buffer_pct": trap_target.buffer_pct,
                        "trap_type": trap_target.trap_type,
                        "urgency": trap_target.urgency,
                    }
                    await broadcast_market_event("TRAP_ALERT", trap_data)

            except Exception as e:
                logger.error("Queue consumer error: %s", e)
            finally:
                bus.queue.task_done()


async def run_uvicorn():
    config = uvicorn.Config(
        app=app,
        host="0.0.0.0",
        port=PORT,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    await server.serve()


async def main():
    logger.info("==================================================")
    logger.info(" BOOTING KAIROS-SOLO // COMMANDER ENGINE v0.1.0   ")
    logger.info("==================================================")

    bus = EventBus()

    # KAIROS-SOLO Virtual Execution Vault
    ledger = VirtualMarginLedger()
    tracker = PositionTracker()
    gateway = ExecutionGateway(ledger, tracker)

    # Sovereign 1-on-1 Commander Agent
    commander_agent = CommanderAgentBot(
        bot_token=TELEGRAM_BOT_TOKEN,
        commander_chat_id=COMMANDER_CHAT_ID,
        execution_gateway=gateway,
        ledger=ledger,
        tracker=tracker,
        mini_app_url=MINI_APP_URL,
    )

    dispatcher = UniversalDispatcher(
        bot_token=TELEGRAM_BOT_TOKEN,
        chat_id=COMMANDER_CHAT_ID,
        mini_app_url=MINI_APP_URL,
        commander_chat_id=COMMANDER_CHAT_ID,
        wallet_registry=wallet_registry,
        ai_copilot=ai_copilot,
    )

    convergence_engine = ConvergenceEngine(window_seconds=900)

    broadcaster = SignalBroadcaster(
        bot_token=TELEGRAM_BOT_TOKEN,
        rate_limit_per_sec=15.0,
    )

    rpc_sentinel = RpcSentinel(
        bot_token=TELEGRAM_BOT_TOKEN,
        commander_chat_id=COMMANDER_CHAT_ID,
        health_check_interval=30,
    )

    for module_cls in ALL_MODULES:
        instance = module_cls()
        bus.register_module(instance)

    logger.info("Registered %d domain modules into central EventBus.", len(ALL_MODULES))

    await asyncio.gather(
        supervised_task(bus.start_hyperliquid_listener, "HyperCore-Stream"),
        supervised_task(bus.start_evm_poller, "Arbitrum-EVM-Poller"),
        supervised_task(
            lambda: queue_consumer(
                bus, dispatcher, convergence_engine, broadcaster, gateway, commander_agent
            ),
            "Queue-Consumer",
        ),
        supervised_task(commander_agent.start, "Commander-1on1-Agent"),
        supervised_task(broadcaster.start, "Outbox-Broadcaster"),
        supervised_task(rpc_sentinel.start, "RPC-Circuit-Sentinel"),
        supervised_task(run_uvicorn, "FastAPI-TMA-Server"),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("KAIROS-SOLO Runtime terminated safely.")
