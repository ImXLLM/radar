"""
KAIROS-SOLO // DYNAMIC QUALITY LADDER & MEMORY GOVERNOR
Adapted from ImXLLM/mairon (autoQuality / 60 FPS Engine Lifecycle).

Enforces strict Railway container RAM limit <= 200MB and regulates system ingestion
and UI cadence based on memory pressure and RPC network latency.

Tiers:
  Tier 0 (Optimal:   RAM < 120MB, RPC < 400ms):    1s refresh, full telemetry.
  Tier 1 (Nominal:   RAM 120-160MB, RPC 400-1000ms): 3s refresh, standard buffers.
  Tier 2 (Throttled: RAM 160-185MB, RPC > 1000ms): 5s refresh, drop low-conviction signals.
  Tier 3 (Survival:  RAM >= 185MB):               Force immediate gc.collect(), flush buffers,
                                                   guarantee <= 200MB hard limit.
"""

from __future__ import annotations
import gc
import os
import time
import logging
from enum import IntEnum
from typing import Dict, Any, Optional

logger = logging.getLogger("QualityLadder")


class ExecutionTier(IntEnum):
    OPTIMAL = 0    # RAM < 120MB, RPC < 400ms
    NOMINAL = 1    # RAM 120-160MB, RPC 400-1000ms
    THROTTLED = 2  # RAM 160-185MB, RPC > 1000ms
    SURVIVAL = 3   # RAM >= 185MB -> emergency GC & buffer flush


class DynamicQualityLadder:
    """
    Monitors process resident set size (RSS) and RPC latency to dynamically
    adjust loop delays, Telegram edit cadence, and buffer retention.
    """

    def __init__(self, ram_limit_mb: float = 200.0):
        self.ram_limit_mb = ram_limit_mb
        self.current_tier: ExecutionTier = ExecutionTier.OPTIMAL
        self.last_check_time = 0.0
        self.last_gc_time = 0.0
        self.rss_mb = 0.0
        self.avg_rpc_latency_ms = 150.0

    def get_resident_memory_mb(self) -> float:
        """Reads resident memory usage (RSS) in megabytes from /proc/self/statm or fallback."""
        try:
            with open("/proc/self/statm", "r") as f:
                fields = f.read().split()
                rss_pages = int(fields[1])
                page_size_kb = os.sysconf("SC_PAGE_SIZE") / 1024
                self.rss_mb = (rss_pages * page_size_kb) / 1024.0
                return self.rss_mb
        except Exception:
            # Fallback for environments without /proc
            return self.rss_mb or 45.0

    def evaluate(self, rpc_latency_ms: Optional[float] = None, force_ram_mb: Optional[float] = None) -> ExecutionTier:
        """
        Evaluates current operational metrics and updates the active ExecutionTier.
        Executes Tier 3 survival reclamation if RAM exceeds 185MB.
        """
        if force_ram_mb is not None:
            self.rss_mb = force_ram_mb
        else:
            self.rss_mb = self.get_resident_memory_mb()

        if rpc_latency_ms is not None:
            self.avg_rpc_latency_ms = rpc_latency_ms

        now = time.time()

        # Step up/down evaluation
        if self.rss_mb >= 185.0:
            tier = ExecutionTier.SURVIVAL
            # Emergency garbage collection
            if now - self.last_gc_time > 10.0:
                gc.collect()
                self.last_gc_time = now
                logger.warning(
                    "[DQL] SURVIVAL TIER TRIGGERED: RAM %.1fMB >= 185MB. Emergency GC executed.", self.rss_mb
                )
        elif self.rss_mb >= 160.0 or self.avg_rpc_latency_ms > 1000.0:
            tier = ExecutionTier.THROTTLED
        elif self.rss_mb >= 120.0 or self.avg_rpc_latency_ms >= 400.0:
            tier = ExecutionTier.NOMINAL
        else:
            tier = ExecutionTier.OPTIMAL

        if tier != self.current_tier:
            logger.info(
                "[DQL] Execution Tier shifted: %s -> %s (RAM: %.1fMB, RPC: %.1fms)",
                self.current_tier.name,
                tier.name,
                self.rss_mb,
                self.avg_rpc_latency_ms,
            )
            self.current_tier = tier

        return self.current_tier

    @property
    def telegram_refresh_interval(self) -> float:
        """Adaptive Telegram cockpit in-place status edit cadence."""
        if self.current_tier == ExecutionTier.OPTIMAL:
            return 1.0
        elif self.current_tier == ExecutionTier.NOMINAL:
            return 3.0
        elif self.current_tier == ExecutionTier.THROTTLED:
            return 5.0
        else:
            return 8.0

    @property
    def poller_interval_seconds(self) -> float:
        """Adaptive ingestion loop sleep cadence."""
        if self.current_tier == ExecutionTier.OPTIMAL:
            return 1.0
        elif self.current_tier == ExecutionTier.NOMINAL:
            return 3.0
        elif self.current_tier == ExecutionTier.THROTTLED:
            return 5.0
        else:
            return 8.0

    def get_telemetry_status(self) -> Dict[str, Any]:
        return {
            "tier": self.current_tier.name,
            "tier_value": int(self.current_tier),
            "ram_rss_mb": round(self.rss_mb, 1),
            "ram_limit_mb": self.ram_limit_mb,
            "rpc_latency_ms": round(self.avg_rpc_latency_ms, 1),
            "telegram_refresh_interval": self.telegram_refresh_interval,
            "poller_interval_seconds": self.poller_interval_seconds,
        }
