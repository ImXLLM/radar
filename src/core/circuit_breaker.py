"""
KAIROS-SOLO // HARD DRAWDOWN STOP-LOSS SENTINEL & MULTI-RPC CIRCUIT BREAKER
Module: src/core/circuit_breaker.py (v1.3.0-IMPENETRABLE)

1. Hard Equity Floor Surveillance:
   If aggregate mark-to-market account equity falls <= $70.00 (30% max capital drawdown limit),
   immediately executes emergency panic liquidation of all open virtual positions,
   disarms Autopilot fail-closed, and dispatches a high-priority alert.

2. 3-RPC Stasis Mode:
   If all configured Arbitrum RPCs fail simultaneously, enters Emergency Stasis:
   halts all new order entries while keeping active stop-loss monitoring alive.
"""

from __future__ import annotations
import logging
from typing import Dict, Any, Optional, Callable

logger = logging.getLogger("CircuitBreaker")

HARD_EQUITY_FLOOR_USD = 70.00  # 30% max drawdown limit from $100 starting capital


class HardDrawdownSentinel:
    """
    Continuous equity floor watchdog protecting Commander capital.
    Triggers fail-closed liquidation when equity <= $70.00.
    """

    def __init__(
        self,
        floor_usd: float = HARD_EQUITY_FLOOR_USD,
        alert_callback: Optional[Callable[[str], Any]] = None,
    ):
        self.floor_usd = floor_usd
        self.alert_callback = alert_callback
        self.tripped = False
        self.stasis_mode = False

    def evaluate_equity(self, equity_usd: float, runtime: Any) -> bool:
        """
        Evaluates current mark-to-market equity.
        Returns True if tripped (emergency liquidation executed).
        """
        if equity_usd <= self.floor_usd:
            if not self.tripped:
                self.tripped = True
                logger.critical(
                    "🚨 HARD DRAWDOWN SENTINEL TRIPPED: Equity $%.2f <= Floor $%.2f. Executing emergency liquidation!",
                    equity_usd,
                    self.floor_usd,
                )
                # 1. Liquidate all active positions
                closed = runtime.emergency_liquidate_all()
                # 2. Disarm autopilot fail-closed
                runtime.autopilot = False
                runtime.gateway.set_mode("MANUAL_TAP")

                msg = (
                    f"🚨 <b>CRITICAL DEFENSE TRIGGERED // HARD DRAWDOWN FLOOR</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"• <b>Trigger Equity:</b> <code>${equity_usd:.2f} USD</code> (Floor: ${self.floor_usd:.2f})\n"
                    f"• <b>Action:</b> {closed} open positions emergency liquidated.\n"
                    f"• <b>Autopilot:</b> DISARMED FAIL-CLOSED (Capital Preservation Invariant).\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<i>Commander intervention required to re-engage Autopilot.</i>"
                )
                if self.alert_callback:
                    try:
                        self.alert_callback(msg)
                    except Exception as e:
                        logger.error("Failed to execute alert callback: %s", e)
            return True

        return False

    def set_stasis_mode(self, enabled: bool, reason: str = ""):
        """Toggles Emergency 3-RPC Stasis Mode."""
        if enabled != self.stasis_mode:
            self.stasis_mode = enabled
            if enabled:
                logger.warning("🚨 EMERGENCY STASIS ACTIVATED: %s. New order entries halted.", reason)
            else:
                logger.info("🟢 EMERGENCY STASIS DEACTIVATED: Normal order execution restored.")

    def can_open_position(self) -> bool:
        """Returns False if Hard Floor is tripped or RPC Stasis is active."""
        return not self.tripped and not self.stasis_mode
