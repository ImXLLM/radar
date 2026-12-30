"""
KAIROS-SOLO // PUSH-SENTRY DISASTER ALERTS & HEARTBEAT WATCHDOG
Module: src/core/heartbeat_watchdog.py (v1.3.0-IMPENETRABLE)

Monitors epoch ticks for:
  1. last_hyperliquid_tick
  2. last_arbitrum_rpc_tick

If no tick is received for > 60 seconds:
  - Automatically disarms Autopilot fail-closed to prevent trading on stale data.
  - Dispatches an unthrottled high-priority siren to COMMANDER_CHAT_ID.
  - Automatically resumes and notifies the Commander when feeds recover.
"""

from __future__ import annotations
import time
import logging
from typing import Optional, Callable, Dict, Any

logger = logging.getLogger("HeartbeatWatchdog")

HEARTBEAT_TIMEOUT_SECONDS = 60.0


class HeartbeatWatchdog:
    """
    Watches ingestion feed vitality and triggers emergency fail-closed stasis
    when ticks go stale (> 60s).
    """

    def __init__(
        self,
        timeout_seconds: float = HEARTBEAT_TIMEOUT_SECONDS,
        alert_callback: Optional[Callable[[str], Any]] = None,
    ):
        self.timeout_seconds = timeout_seconds
        self.alert_callback = alert_callback

        now = time.time()
        self.last_hyperliquid_tick = now
        self.last_arbitrum_rpc_tick = now

        self.hl_stale = False
        self.rpc_stale = False
        self.in_stasis = False

    def record_hyperliquid_tick(self):
        self.last_hyperliquid_tick = time.time()
        if self.hl_stale:
            self.hl_stale = False
            logger.info("🟢 Hyperliquid L1 WebSocket feed recovered.")
            self._evaluate_recovery()

    def record_arbitrum_rpc_tick(self):
        self.last_arbitrum_rpc_tick = time.time()
        if self.rpc_stale:
            self.rpc_stale = False
            logger.info("🟢 Arbitrum RPC feed recovered.")
            self._evaluate_recovery()

    def evaluate(self, runtime: Any) -> Dict[str, Any]:
        """
        Evaluates feed latencies against the 60s timeout threshold.
        Returns status dictionary and triggers stasis if stale.
        """
        now = time.time()
        hl_lag = now - self.last_hyperliquid_tick
        rpc_lag = now - self.last_arbitrum_rpc_tick

        tripped_now = False

        if hl_lag > self.timeout_seconds and not self.hl_stale:
            self.hl_stale = True
            tripped_now = True
            logger.warning("⚠️ Hyperliquid L1 tick timeout (lag: %.1fs > %.1fs)", hl_lag, self.timeout_seconds)

        if rpc_lag > self.timeout_seconds and not self.rpc_stale:
            self.rpc_stale = True
            tripped_now = True
            logger.warning("⚠️ Arbitrum RPC tick timeout (lag: %.1fs > %.1fs)", rpc_lag, self.timeout_seconds)

        if (self.hl_stale or self.rpc_stale) and not self.in_stasis:
            self.in_stasis = True
            # Disarm autopilot
            was_auto = runtime.autopilot
            runtime.autopilot = False
            runtime.gateway.set_mode("MANUAL_TAP")

            stale_feed = "Hyperliquid L1" if self.hl_stale and not self.rpc_stale else (
                "Arbitrum RPC" if self.rpc_stale and not self.hl_stale else "Hyperliquid & Arbitrum"
            )

            msg = (
                f"⚠️ <b>SENTRY ALARM // FEED HEARTBEAT TIMEOUT (> 60s)</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Affected Feeds:</b> <code>{stale_feed}</code>\n"
                f"• <b>HL Lag:</b> {hl_lag:.1f}s | <b>RPC Lag:</b> {rpc_lag:.1f}s\n"
                f"• <b>Protective Action:</b> Autopilot DISARMED fail-closed.\n"
                f"• <b>Status:</b> Safe Stasis Mode active. Awaiting feed recovery...\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"<i>No orders will be executed on stale or dislocated data.</i>"
            )
            if self.alert_callback:
                try:
                    self.alert_callback(msg)
                except Exception as e:
                    logger.error("Failed to execute watchdog alert callback: %s", e)

        return {
            "in_stasis": self.in_stasis,
            "hl_lag_seconds": round(hl_lag, 1),
            "rpc_lag_seconds": round(rpc_lag, 1),
            "hl_stale": self.hl_stale,
            "rpc_stale": self.rpc_stale,
        }

    def _evaluate_recovery(self):
        if not self.hl_stale and not self.rpc_stale and self.in_stasis:
            self.in_stasis = False
            msg = (
                f"🟢 <b>SENTRY NOTICE // FEEDS RECOVERED</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"• All monitored feeds have verified live heartbeats.\n"
                f"• Safe Stasis Mode DEACTIVATED.\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"<i>Autopilot ready for manual re-engagement.</i>"
            )
            if self.alert_callback:
                try:
                    self.alert_callback(msg)
                except Exception as e:
                    logger.error("Failed to execute recovery callback: %s", e)
