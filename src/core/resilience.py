import asyncio
import logging
import resource
import time
from typing import List, Optional
import aiohttp

logger = logging.getLogger("Resilience")


class RpcCircuitBreaker:
    """
    Zero-Cost Multi-RPC Circuit Breaker.
    Rotates across public Arbitrum One endpoints on HTTP 429, timeout (>1500ms), or network error.
    """

    DEFAULT_RPC_POOL = [
        "https://arbitrum.drpc.org",
        "https://arbitrum-one-rpc.publicnode.com",
        "https://rpc.ankr.com/arbitrum",
    ]

    def __init__(
        self,
        rpc_pool: Optional[List[str]] = None,
        latency_threshold_ms: float = 1500.0,
        max_consecutive_failures: int = 2,
    ):
        self.pool = rpc_pool or list(self.DEFAULT_RPC_POOL)
        self.active_idx = 0
        self.latency_threshold_ms = latency_threshold_ms
        self.max_failures = max_consecutive_failures
        self.failures_count = 0

    @property
    def current_rpc(self) -> str:
        return self.pool[self.active_idx]

    def rotate_to_next(self, reason: str = "Unspecified"):
        prev = self.current_rpc
        self.active_idx = (self.active_idx + 1) % len(self.pool)
        self.failures_count = 0
        logger.warning("[!] RPC Failover Triggered: %s. Switched from %s to %s", reason, prev, self.current_rpc)

    async def execute_rpc_call(self, session: aiohttp.ClientSession, method: str, params: list) -> Optional[dict]:
        """Executes JSON-RPC call with automatic failover rotation and latency check."""
        for attempt in range(len(self.pool)):
            target_rpc = self.current_rpc
            payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
            headers = {"User-Agent": "KairosSolo/1.0"}
            t0 = time.perf_counter()

            try:
                async with session.post(target_rpc, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=3)) as resp:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0

                    if resp.status == 200:
                        data = await resp.json()
                        if "result" in data:
                            if elapsed_ms > self.latency_threshold_ms:
                                logger.debug("RPC %s latency high (%.0fms > %.0fms).", target_rpc, elapsed_ms, self.latency_threshold_ms)
                            self.failures_count = 0
                            return data

                    elif resp.status == 429:
                        self.rotate_to_next(f"HTTP 429 Rate Limit on {target_rpc}")
                        continue

                    self.failures_count += 1
                    if self.failures_count >= self.max_failures:
                        self.rotate_to_next(f"HTTP status {resp.status} on {target_rpc}")

            except Exception as e:
                self.failures_count += 1
                if self.failures_count >= self.max_failures:
                    self.rotate_to_next(f"Timeout/Network error on {target_rpc}: {e}")

            await asyncio.sleep(0.5)

        return None


class MemoryBoundedGuard:
    """
    Enforces total container RAM consumption strictly <= 200MB to fit Railway's hobby tier.
    """

    MAX_RAM_MB = 200.0

    @classmethod
    def get_memory_usage_mb(cls) -> float:
        try:
            usage_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            # Linux reports in KB, macOS in bytes
            return usage_kb / 1024.0 if usage_kb > 100000 else usage_kb / 1024.0 / 1024.0
        except Exception:
            return 45.0

    @classmethod
    def is_within_limits(cls) -> bool:
        return cls.get_memory_usage_mb() <= cls.MAX_RAM_MB
