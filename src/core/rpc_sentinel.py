import asyncio
import logging
import time
from typing import List, Dict, Any, Optional
import aiohttp

logger = logging.getLogger("RpcSentinel")


class RpcNode:
    def __init__(self, name: str, http_url: str, ws_url: Optional[str] = None):
        self.name = name
        self.http_url = http_url
        self.ws_url = ws_url
        self.consecutive_failures = 0
        self.latency_ms = 0.0
        self.is_healthy = True


class RpcSentinel:
    """
    GEM C: Zero-KYC Multi-RPC Circuit Breaker & Health Sentry (Adapted from MaironCode monitoring pattern).
    Monitors Arbitrum One RPC endpoints with automatic failover, latency checks,
    and Telegram notifications to COMMANDER_CHAT_ID on circuit state trips.
    """

    DEFAULT_NODES = [
        RpcNode(
            name="dRPC Arbitrum",
            http_url="https://arbitrum.drpc.org",
            ws_url="wss://arbitrum.drpc.org",
        ),
        RpcNode(
            name="PublicNode Arbitrum",
            http_url="https://arbitrum-one-rpc.publicnode.com",
            ws_url="wss://arbitrum-one-rpc.publicnode.com",
        ),
        RpcNode(
            name="Ankr Arbitrum",
            http_url="https://rpc.ankr.com/arbitrum",
            ws_url=None,
        ),
    ]

    def __init__(
        self,
        bot_token: Optional[str] = None,
        commander_chat_id: Optional[str] = None,
        nodes: Optional[List[RpcNode]] = None,
        health_check_interval: int = 30,
        latency_threshold_ms: float = 1500.0,
        failure_threshold: int = 3,
    ):
        self.bot_token = bot_token
        self.commander_chat_id = commander_chat_id
        self.nodes = nodes or self.DEFAULT_NODES
        self.active_index = 0
        self.health_check_interval = health_check_interval
        self.latency_threshold_ms = latency_threshold_ms
        self.failure_threshold = failure_threshold
        self._running = False

    @property
    def active_node(self) -> RpcNode:
        return self.nodes[self.active_index]

    @property
    def active_http_url(self) -> str:
        return self.nodes[self.active_index].http_url

    @property
    def active_ws_url(self) -> Optional[str]:
        return self.nodes[self.active_index].ws_url

    async def start(self):
        """Asynchronous sentry loop probing active RPC and fallbacks."""
        self._running = True
        logger.info(
            "RPC Sentinel online. Active Primary: [%s] (%s)",
            self.active_node.name,
            self.active_node.http_url,
        )

        async with aiohttp.ClientSession() as session:
            while self._running:
                try:
                    await self._check_active_node_health(session)
                except asyncio.CancelledError:
                    logger.info("RPC Sentinel cancelled.")
                    break
                except Exception as e:
                    logger.error("Error in RPC Sentinel health check: %s", e)

                await asyncio.sleep(self.health_check_interval)

    def stop(self):
        self._running = False

    async def probe_node(self, session: aiohttp.ClientSession, node: RpcNode) -> bool:
        """Pings an RPC node via eth_blockNumber to test responsiveness and latency."""
        payload = {
            "jsonrpc": "2.0",
            "method": "eth_blockNumber",
            "params": [],
            "id": 1,
        }
        headers = {"User-Agent": "SmartMoneyRadar/2.0"}
        start_t = time.perf_counter()

        try:
            async with session.post(
                node.http_url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=4),
            ) as resp:
                elapsed = (time.perf_counter() - start_t) * 1000.0
                node.latency_ms = round(elapsed, 1)

                if resp.status == 200:
                    data = await resp.json()
                    if "result" in data:
                        node.consecutive_failures = 0
                        node.is_healthy = node.latency_ms <= self.latency_threshold_ms
                        return node.is_healthy

                node.consecutive_failures += 1
                node.is_healthy = False
                return False

        except Exception:
            node.consecutive_failures += 1
            node.is_healthy = False
            node.latency_ms = 9999.0
            return False

    async def _check_active_node_health(self, session: aiohttp.ClientSession):
        """Monitors current primary node; if degraded, trips circuit and executes failover."""
        curr = self.active_node
        is_healthy = await self.probe_node(session, curr)

        if not is_healthy and curr.consecutive_failures >= self.failure_threshold:
            logger.warning(
                "[!] RPC CIRCUIT BREAKER TRIPPED for [%s]! Failures: %d, Latency: %.1fms.",
                curr.name,
                curr.consecutive_failures,
                curr.latency_ms,
            )
            await self._trigger_failover(session, curr)

    async def _trigger_failover(self, session: aiohttp.ClientSession, failed_node: RpcNode):
        """Iterates through fallback pool to select the healthiest operational node."""
        prev_node = failed_node
        for idx, node in enumerate(self.nodes):
            if idx == self.active_index:
                continue

            logger.info("Testing fallback node candidate: [%s]...", node.name)
            if await self.probe_node(session, node):
                self.active_index = idx
                logger.info(
                    "[OK] Failover successful! New Active Node: [%s] (Latency: %.1fms)",
                    node.name,
                    node.latency_ms,
                )

                # Alert Commander via Telegram
                if self.bot_token and self.commander_chat_id:
                    await self._notify_commander_failover(session, prev_node, node)
                return

        logger.critical("[CRITICAL] ALL ARBITRUM RPC NODES ARE EXPERIENCING OUTAGES!")

    async def _notify_commander_failover(
        self,
        session: aiohttp.ClientSession,
        prev_node: RpcNode,
        new_node: RpcNode,
    ):
        """Dispatches circuit breaker notification to Commander."""
        text = (
            "<b>⚠️ RPC CIRCUIT BREAKER TRIPPED</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Primary:</b> {prev_node.name} [DEGRADED]\n"
            f"<b>Switched to:</b> {new_node.name} [ACTIVE]\n"
            f"<b>Latency:</b> {new_node.latency_ms:.0f}ms\n"
            f"<b>Endpoint:</b> <code>{new_node.http_url}</code>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "<i>On-chain invoice verification & log decoders preserved.</i>"
        )
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": self.commander_chat_id,
            "text": text,
            "parse_mode": "HTML",
        }
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    logger.info("Sent RPC Circuit Breaker notification to Commander.")
        except Exception as e:
            logger.warning("Failed to notify commander of RPC failover: %s", e)
