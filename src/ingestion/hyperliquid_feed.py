import asyncio
import json
import logging
from typing import Callable, Optional
import aiohttp

logger = logging.getLogger("HyperliquidFeed")


class HyperliquidFeed:
    """
    Ingests live Tendermint L1 WebSocket trades for BTC, ETH, BNB, and SOL.
    """

    WS_URL = "wss://api.hyperliquid.xyz/ws"

    def __init__(self, on_trade_callback: Callable):
        self.on_trade = on_trade_callback
        self._running = False

    async def start(self):
        self._running = True
        logger.info("Hyperliquid L1 Feed worker online.")
        while self._running:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.ws_connect(self.WS_URL, timeout=aiohttp.ClientTimeout(total=10)) as ws:
                        for coin in ["BTC", "ETH", "BNB", "SOL"]:
                            await ws.send_json({
                                "method": "subscribe",
                                "subscription": {"type": "trades", "coin": coin},
                            })
                        while self._running:
                            msg = await ws.receive()
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                data = json.loads(msg.data)
                                if data.get("channel") == "trades":
                                    await self.on_trade(data)
                            elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                                break
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Hyperliquid WS disconnected: %s. Reconnecting in 3s...", e)
                await asyncio.sleep(3)

    def stop(self):
        self._running = False
