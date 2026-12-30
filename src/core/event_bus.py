import asyncio
import json
import logging
from typing import Dict, Any, List, Optional
import aiohttp
import websockets
from src.core.base_module import BaseAssetModule
from src.core.types import NormalizedTradeEvent, ProtocolType

logger = logging.getLogger("EventBus")

HYPERLIQUID_WSS_URL = "wss://api.hyperliquid.xyz/ws"

PUBLIC_ARBITRUM_RPCS = [
    "https://arbitrum.drpc.org",
    "https://arb1.arbitrum.io/rpc",
    "https://arbitrum-one-rpc.publicnode.com",
    "https://1rpc.io/arb",
    "https://arbitrum.meowrpc.com",
]


class EventBus:
    """
    Decoupled Event Bus that registers domain modules and routes raw protocol feeds.
    Provides non-blocking event queuing with zero shared state.
    """

    def __init__(self):
        self.modules: List[BaseAssetModule] = []
        self.queue: asyncio.Queue[NormalizedTradeEvent] = asyncio.Queue()

    def register_module(self, module: BaseAssetModule):
        self.modules.append(module)
        logger.info(f"Registered module: [{module.symbol}] ({module.__class__.__name__})")

    async def start_hyperliquid_listener(self):
        """Dedicated persistent stream worker for Hyperliquid feeds."""
        hl_modules = [m for m in self.modules if m.subscribe_requirements().get("protocol") == "HYPERLIQUID"]
        if not hl_modules:
            return

        tracked_users = {}
        for m in hl_modules:
            tracked_users.update(m.tracked_entities)

        while True:
            try:
                logger.info(f"Connecting to HyperCore WS: {HYPERLIQUID_WSS_URL}")
                async with websockets.connect(HYPERLIQUID_WSS_URL, ping_interval=20, ping_timeout=10) as ws:
                    for addr in tracked_users:
                        sub_msg = {
                            "method": "subscribe",
                            "subscription": {"type": "userEvents", "user": addr.lower()},
                        }
                        await ws.send(json.dumps(sub_msg))
                    logger.info("Subscribed to %d HyperCore user accounts", len(tracked_users))

                    while True:
                        msg = await ws.recv()
                        raw_payload = json.loads(msg)

                        for module in hl_modules:
                            event = module.decode_event(raw_payload)
                            if event and module.filter_event(event):
                                await self.queue.put(event)

            except (websockets.ConnectionClosed, asyncio.TimeoutError) as e:
                logger.warning(f"HyperCore WS dropped ({e}). Reconnecting in 3s...")
                await asyncio.sleep(3)
            except Exception as e:
                logger.error(f"HyperCore WS error: {e}")
                await asyncio.sleep(5)

    async def start_evm_poller(self):
        """Dedicated failover poller for Arbitrum/EVM contracts (gTrade & Ostium)."""
        evm_modules = [m for m in self.modules if m.subscribe_requirements().get("protocol") == "EVM"]
        if not evm_modules:
            return

        contract_addresses = set()
        for m in evm_modules:
            addrs = m.subscribe_requirements().get("contracts", [])
            contract_addresses.update(addrs)

        contract_list = list(contract_addresses)
        rpc_idx = 0
        last_block = 0
        headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}

        async with aiohttp.ClientSession() as session:
            # Sync initial block
            while last_block == 0:
                active_rpc = PUBLIC_ARBITRUM_RPCS[rpc_idx]
                try:
                    payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}
                    async with session.post(active_rpc, json=payload, headers=headers, timeout=5) as resp:
                        if resp.status == 200:
                            res = await resp.json()
                            last_block = int(res["result"], 16)
                            logger.info(f"EVM Poller synced at block {last_block} via {active_rpc}")
                        else:
                            rpc_idx = (rpc_idx + 1) % len(PUBLIC_ARBITRUM_RPCS)
                except Exception:
                    rpc_idx = (rpc_idx + 1) % len(PUBLIC_ARBITRUM_RPCS)
                    await asyncio.sleep(1)

            while True:
                active_rpc = PUBLIC_ARBITRUM_RPCS[rpc_idx]
                try:
                    payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}
                    async with session.post(active_rpc, json=payload, headers=headers, timeout=4) as resp:
                        res = await resp.json()
                        current_block = int(res["result"], 16)

                    if current_block > last_block:
                        from_blk = hex(last_block + 1)
                        to_blk = hex(min(current_block, last_block + 20))

                        query = {
                            "jsonrpc": "2.0",
                            "id": 2,
                            "method": "eth_getLogs",
                            "params": [
                                {
                                    "address": contract_list,
                                    "fromBlock": from_blk,
                                    "toBlock": to_blk,
                                }
                            ],
                        }
                        async with session.post(active_rpc, json=query, headers=headers, timeout=5) as resp:
                            res = await resp.json()
                            logs = res.get("result", [])
                            for log in logs:
                                for module in evm_modules:
                                    event = module.decode_event(log)
                                    if event and module.filter_event(event):
                                        await self.queue.put(event)

                        last_block = min(current_block, last_block + 20)

                    await asyncio.sleep(2.0)
                except Exception as e:
                    logger.warning(f"EVM RPC {active_rpc} error: {e}. Rotating...")
                    rpc_idx = (rpc_idx + 1) % len(PUBLIC_ARBITRUM_RPCS)
                    await asyncio.sleep(2.0)
