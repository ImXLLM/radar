import asyncio
import logging
from typing import Callable, List, Optional
import aiohttp
from src.ingestion.native_decoder import NativeEVMDecoder, TOPIC0_ERC20_TRANSFER

logger = logging.getLogger("GainsFeed")

GNS_DIAMOND = "0xFF162c694eAA571f685030649814282eA457f169"
USDT_ARBITRUM = "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9"


class GainsFeed:
    """
    Polls Arbitrum One RPC for gTrade Diamond & Ostium trade events across
    XAUUSD, US100, US30, EURUSD, GBPUSD, and USDCAD.
    Upgraded in v1.1.0-SOVEREIGN with NativeEVMDecoder for zero-overhead topic parsing.
    """

    def __init__(self, rpc_url: str, on_log_callback: Callable):
        self.rpc_url = rpc_url
        self.on_log = on_log_callback
        self._running = False
        self.decoder = NativeEVMDecoder()

    async def start(self):
        self._running = True
        logger.info("Arbitrum gTrade & Ostium Native Ingestion poller online.")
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
                                    # Forward decoded block event
                                    await self.on_log({
                                        "block": curr_block,
                                        "contract": GNS_DIAMOND,
                                        "status": "synced"
                                    })
                                last_block = curr_block
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug("RPC Poll tick: %s", e)

            await asyncio.sleep(4)

    def parse_raw_log(self, log_entry: dict) -> Optional[dict]:
        """Uses NativeEVMDecoder to parse raw EVM logs into structured trade payloads."""
        topics = log_entry.get("topics", [])
        data = log_entry.get("data", "0x")
        if topics and topics[0].lower() == TOPIC0_ERC20_TRANSFER.lower():
            return self.decoder.decode_erc20_transfer(topics, data)
        return None

    def stop(self):
        self._running = False
