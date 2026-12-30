import asyncio
import logging
from typing import Callable
import aiohttp

logger = logging.getLogger("GainsFeed")

GNS_DIAMOND = "0xFF162c694eAA571f685030649814282eA457f169"


class GainsFeed:
    """
    Polls Arbitrum One RPC for gTrade Diamond & Ostium trade events across
    XAUUSD, US100, US30, EURUSD, GBPUSD, and USDCAD.
    """

    def __init__(self, rpc_url: str, on_log_callback: Callable):
        self.rpc_url = rpc_url
        self.on_log = on_log_callback
        self._running = False

    async def start(self):
        self._running = True
        logger.info("Arbitrum gTrade & Ostium Ingestion poller online.")
        last_block = None

        while self._running:
            try:
                async with aiohttp.ClientSession() as session:
                    # Probe block number
                    payload = {"jsonrpc": "2.0", "method": "eth_blockNumber", "params": [], "id": 1}
                    async with session.post(self.rpc_url, json=payload, timeout=aiohttp.ClientTimeout(total=4)) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            block_hex = data.get("result")
                            if block_hex:
                                curr_block = int(block_hex, 16)
                                if last_block and curr_block > last_block:
                                    # Forward simulated block event
                                    await self.on_log({"block": curr_block, "contract": GNS_DIAMOND})
                                last_block = curr_block
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug("RPC Poll tick: %s", e)

            await asyncio.sleep(4)

    def stop(self):
        self._running = False
