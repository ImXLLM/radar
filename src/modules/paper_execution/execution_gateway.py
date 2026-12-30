import logging
import time
from typing import Dict, Any, Optional
from src.modules.paper_execution.virtual_ledger import VirtualMarginLedger
from src.modules.paper_execution.position_tracker import PositionTracker, VirtualPosition
from src.core.types import NormalizedTradeEvent

logger = logging.getLogger("PaperExecution")


class ExecutionGateway:
    """
    Decoupled Gateway for KAIROS-SOLO Virtual Orders.
    Supports MANUAL_TAP and AUTOPILOT execution modes.
    Mirrors whale exits when detected on-chain.
    """

    def __init__(self, ledger: VirtualMarginLedger, tracker: PositionTracker):
        self.ledger = ledger
        self.tracker = tracker
        self.mode = "MANUAL_TAP"  # or "AUTOPILOT"
        self.default_margin = 10.00
        self.default_leverage = 20.0

    def set_mode(self, mode: str):
        if mode in ("MANUAL_TAP", "AUTOPILOT"):
            self.mode = mode
            logger.info("Paper Execution mode switched to: %s", mode)

    def process_whale_event(self, event: NormalizedTradeEvent) -> Optional[VirtualPosition]:
        """
        In AUTOPILOT mode, automatically opens paper position upon receiving high-conviction events.
        In all modes, mirrors whale exits if closing PnL is emitted.
        """
        # 1. Whale Exit Mirroring
        if event.realized_pnl_usd is not None and event.realized_pnl_usd != 0.0:
            for open_pos in self.tracker.get_open_positions():
                if open_pos.symbol == event.symbol and open_pos.whale_address == event.entity.address:
                    logger.info("Whale %s closed on-chain. Mirroring exit on paper position %s", event.entity.handle, open_pos.position_id)
                    return self.close_virtual_position(open_pos.position_id, event.price)

        # 2. AUTOPILOT Execution
        if self.mode == "AUTOPILOT" and event.size_usd >= 150000.0:
            pos_id = f"pos-{int(time.time())}-{event.symbol.lower()}"
            return self.open_virtual_position(
                position_id=pos_id,
                symbol=event.symbol,
                side=event.side.value,
                entry_price=event.price,
                margin=self.default_margin,
                leverage=self.default_leverage,
                whale_address=event.entity.address,
            )

        return None

    def open_virtual_position(
        self,
        position_id: str,
        symbol: str,
        side: str,
        entry_price: float,
        margin: float = 10.00,
        leverage: float = 20.0,
        whale_address: Optional[str] = None,
    ) -> Optional[VirtualPosition]:
        """Locks margin in ledger and registers open position in tracker."""
        allocated = self.ledger.allocate_margin(margin)
        if not allocated:
            logger.warning("Insufficient free margin to allocate $%.2f for %s", margin, symbol)
            return None

        pos = self.tracker.open_position(
            position_id=position_id,
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            margin=margin,
            leverage=leverage,
            whale_address=whale_address,
        )
        logger.info("Opened KAIROS-SOLO Paper Position: %s %s %s @ $%.2f (Margin: $%.2f)", pos.position_id, pos.symbol, pos.side, pos.entry_price, margin)
        return pos

    def open_virtual_position_with_slippage_check(
        self,
        position_id: str,
        symbol: str,
        side: str,
        signal_price: float,
        execution_price: float,
        margin: float = 10.00,
        leverage: float = 20.0,
        whale_address: Optional[str] = None,
        max_slippage_bps: int = 15,
    ) -> Optional[VirtualPosition]:
        """
        Spec-9B Slippage-Gated Order Execution.
        Evaluates abs(execution - signal) / signal <= 15 bps (0.15%).
        Rejects immediately with REJECTED_SLIPPAGE_TOLERANCE_BREACHED if tolerance breached.
        """
        from src.ledger.precise_math import PreciseMath
        if not PreciseMath.verify_slippage(signal_price, execution_price, max_bps=max_slippage_bps):
            deviation_bps = (abs(execution_price - signal_price) / signal_price) * 10000.0
            logger.warning(
                "REJECTED_SLIPPAGE_TOLERANCE_BREACHED: %s Signal $%.2f vs Exec $%.2f (%.1f bps > %d bps max)",
                symbol,
                signal_price,
                execution_price,
                deviation_bps,
                max_slippage_bps,
            )
            return None

        return self.open_virtual_position(
            position_id=position_id,
            symbol=symbol,
            side=side,
            entry_price=execution_price,
            margin=margin,
            leverage=leverage,
            whale_address=whale_address,
        )

    def close_virtual_position(self, position_id: str, exit_price: float) -> Optional[VirtualPosition]:
        """Closes position in tracker and settles PnL + releases margin in ledger."""
        closed_pos = self.tracker.close_position(position_id, exit_price)
        if not closed_pos:
            return None

        self.ledger.release_margin_and_settle(closed_pos.margin_allocated, closed_pos.pnl_usd)
        logger.info("Settled Paper Position %s: PnL $%.2f (%.1f%%)", closed_pos.position_id, closed_pos.pnl_usd, closed_pos.pnl_pct)
        return closed_pos

    def sync_mark_price(self, symbol: str, current_mark_price: float):
        """Updates open positions and handles automatic 90% liquidation settlements."""
        liquidated_positions = self.tracker.update_mark_price(symbol, current_mark_price)
        for liq in liquidated_positions:
            self.ledger.release_margin_and_settle(liq.margin_allocated, liq.pnl_usd)
            logger.warning("LIQUIDATION PROTECTION TRIGGERED on %s %s. Loss settled: -$%.2f", liq.position_id, liq.symbol, abs(liq.pnl_usd))
