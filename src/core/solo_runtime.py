import asyncio
import logging
import os
import time
from typing import Optional, Dict, Any

from src.core.types import NormalizedTradeEvent, TradeSide
from src.core.convergence import ConvergenceEngine
from src.core.trap_engine import TrapEngine
from src.ledger.vault import VirtualMarginLedger, PositionTracker, ExecutionGateway
from src.brain.contextual_bandit import (
    LinUcbConfidenceBandit,
    ExperienceBuffer,
    NightlySynapseDaemon,
    StateVector,
    ActionType,
    calculate_asymmetric_reward,
)
from src.meme.anti_rug import AntiRugGuard, TokenSecurityProfile, CabalRegistry, CabalSnipeSignal
from src.oracle.arbitrage_probe import OracleGapProbe, BasisMonitor
from src.core.circuit_breaker import HardDrawdownSentinel, HARD_EQUITY_FLOOR_USD
from src.core.heartbeat_watchdog import HeartbeatWatchdog

logger = logging.getLogger("SoloRuntime")


class SoloLiveRuntime:
    """
    KAIROS-SOLO v0.5.0-BETA Unified Sovereign Live Runtime.
    Orchestrates all ingestion feeds, virtual margin ledger ($100 account),
    LinUCB confidence weighting, TRAPPED-WHALE FADE RECTIFICATION (buffer <= 2%),
    anti-rug verification, and hot-swappable AUTOPILOT mode.
    """

    def __init__(
        self,
        ledger: Optional[VirtualMarginLedger] = None,
        tracker: Optional[PositionTracker] = None,
        gateway: Optional[ExecutionGateway] = None,
        bandit: Optional[LinUcbConfidenceBandit] = None,
        buffer: Optional[ExperienceBuffer] = None,
    ):
        self.ledger = ledger or VirtualMarginLedger()
        self.tracker = tracker or PositionTracker()
        self.gateway = gateway or ExecutionGateway(self.ledger, self.tracker)
        self.convergence = ConvergenceEngine(window_seconds=900)
        self.trap_engine = TrapEngine()
        self.cabal_registry = CabalRegistry()
        self.exp_buffer = buffer or ExperienceBuffer()
        self.bandit = bandit or LinUcbConfidenceBandit()
        self.synapse = NightlySynapseDaemon(self.exp_buffer, self.bandit)

        self.autopilot = False  # False: Semi-Autonomous with Confirmation | True: Full Autonomous
        self.trade_counter = 1
        self._running = False

        # v1.3.0-IMPENETRABLE Hardening Sentinels
        self.risk_margin_usd = 10.00
        self.risk_leverage = 20.0
        self.drawdown_sentinel = HardDrawdownSentinel(floor_usd=HARD_EQUITY_FLOOR_USD)
        self.heartbeat_watchdog = HeartbeatWatchdog(timeout_seconds=60.0)

    def set_risk_parameters(self, margin_usd: float, leverage: float):
        """Dynamic Tactical Risk Control update."""
        self.risk_margin_usd = max(2.0, min(25.0, float(margin_usd)))
        self.risk_leverage = max(5.0, min(50.0, float(leverage)))
        self.gateway.default_margin = self.risk_margin_usd
        self.gateway.default_leverage = self.risk_leverage
        logger.info("Dynamic Risk updated: Margin $%.2f | Leverage %.0fx", self.risk_margin_usd, self.risk_leverage)

    def check_equity_circuit_breaker(self) -> bool:
        """Evaluates $70.00 hard equity floor."""
        unrealized = self.tracker.get_total_unrealized_pnl()
        state = self.ledger.get_account_state(unrealized)
        return self.drawdown_sentinel.evaluate_equity(state["equity_usd"], self)

    def toggle_autopilot(self) -> bool:
        self.autopilot = not self.autopilot
        self.gateway.set_mode("AUTOPILOT" if self.autopilot else "MANUAL_TAP")
        logger.info("SoloRuntime AUTOPILOT toggled to: %s", self.autopilot)
        return self.autopilot

    def evaluate_whale_signal(self, event: NormalizedTradeEvent) -> Dict[str, Any]:
        """
        Evaluates incoming whale print:
        - Checks Convergence & Liquidation Traps.
        - TRAPPED WHALE RECTIFICATION: If safety_buffer <= 0.02 (2.0%), triggers immediate FADE counter-trade.
        - Contextual bandit selects MIRROR, FADE, or PASS.
        """
        clean_sym = event.symbol.split(" ")[0].upper().replace("/", "")
        self.gateway.sync_mark_price(clean_sym, event.price)

        conv = self.convergence.process_trade(event)
        trap = self.trap_engine.evaluate_trade(event)

        is_trapped = trap is not None and trap.urgency == "CRITICAL" and trap.buffer_pct <= 2.0
        is_conv = conv is not None

        state = StateVector(
            whale_historical_wr=0.75,
            relative_size=min(5.0, event.size_usd / 1000000.0),
            asset_type_code=1.0 if event.category.value == "Crypto" else 2.0,
            convergence_count=2.0 if is_conv else 1.0,
            buffer_pct=trap.buffer_pct if trap else 0.0,
            cvd_delta=0.6 if event.side == TradeSide.LONG else -0.6,
        )

        # Bandit Action Selection (Inverts to FADE if buffer <= 2.0%)
        action, weight = self.bandit.select_action(event.entity.address, state)

        # Force FADE on critical trapped whales regardless of base confidence
        if is_trapped:
            action = ActionType.FADE
            fade_side = "SHORT" if event.side == TradeSide.LONG else "LONG"
        else:
            fade_side = event.side.value if action == ActionType.MIRROR else ("SHORT" if event.side == TradeSide.LONG else "LONG")

        risk_amount = 2.00
        target_profit = 8.00
        executed_pos = None

        # Autopilot Execution if enabled
        if self.autopilot and action in (ActionType.MIRROR, ActionType.FADE):
            # Check circuit breaker and stasis before opening
            if not self.drawdown_sentinel.can_open_position() or self.heartbeat_watchdog.in_stasis:
                logger.warning("Order execution blocked by active Circuit Breaker or Heartbeat Stasis.")
                return {
                    "symbol": clean_sym,
                    "whale_handle": event.entity.handle,
                    "whale_address": event.entity.address,
                    "action": "BLOCKED_CIRCUIT_BREAKER",
                    "direction": fade_side,
                    "price": event.price,
                    "size_usd": event.size_usd,
                    "leverage": self.risk_leverage,
                    "confidence_weight": weight,
                    "is_trapped_fade": is_trapped,
                    "risk_amount": risk_amount,
                    "target_profit": target_profit,
                    "executed_position": None,
                }

            pos_id = f"live-{self.trade_counter}"
            self.trade_counter += 1
            executed_pos = self.gateway.open_virtual_position(
                position_id=pos_id,
                symbol=clean_sym,
                side=fade_side,
                entry_price=event.price,
                margin=self.risk_margin_usd,
                leverage=self.risk_leverage,
                whale_address=event.entity.address,
            )

        return {
            "symbol": clean_sym,
            "whale_handle": event.entity.handle,
            "whale_address": event.entity.address,
            "action": action.value,
            "direction": fade_side,
            "price": event.price,
            "size_usd": event.size_usd,
            "leverage": event.leverage,
            "confidence_weight": weight,
            "is_trapped_fade": is_trapped,
            "risk_amount": risk_amount,
            "target_profit": target_profit,
            "executed_position": executed_pos,
        }

    def verify_and_snipe_cabal(
        self,
        token_profile: TokenSecurityProfile,
        market_cap_usd: float,
        entry_price: float,
        cabal_address: str,
    ) -> Dict[str, Any]:
        """Runs Anti-Rug Guard and snipes Solana Meme if invariants pass."""
        safe, reason = AntiRugGuard.verify_token(token_profile)
        if not safe:
            logger.warning("Cabal candidate %s rejected: %s", token_profile.symbol, reason)
            return {"status": "REJECTED", "reason": reason, "position": None}

        cabal_info = self.cabal_registry.get_cabal(cabal_address)
        cabal_handle = cabal_info.handle if cabal_info else "Solana-Insider"
        win_rate = cabal_info.historical_win_rate if cabal_info else 80.0

        snipe_sig = CabalSnipeSignal(
            token_address=token_profile.token_address,
            symbol=token_profile.symbol,
            market_cap_usd=market_cap_usd,
            cabal_wallet_address=cabal_address,
            cabal_handle=cabal_handle,
            win_rate_pct=win_rate,
            entry_price_usd=entry_price,
            virtual_allocation_usd=5.00,
        )

        pos = None
        if self.autopilot:
            pos_id = f"meme-{self.trade_counter}"
            self.trade_counter += 1
            pos = self.gateway.open_virtual_position(
                position_id=pos_id,
                symbol=f"{token_profile.symbol}/SOL",
                side="LONG",
                entry_price=entry_price,
                margin=5.00,
                leverage=1.0,
                whale_address=cabal_address,
            )

        return {"status": "VERIFIED", "signal": snipe_sig, "position": pos}

    def check_oracle_dislocation(self, symbol: str, l1_price: float, oracle_price: float, lag_ms: int = 1200) -> Optional[Dict[str, Any]]:
        now_ms = int(time.time() * 1000)
        window = OracleGapProbe.evaluate_gap(
            symbol=symbol,
            l1_price=l1_price,
            l1_timestamp_ms=now_ms,
            oracle_price=oracle_price,
            oracle_timestamp_ms=now_ms + lag_ms,
        )
        if window and window.actionable:
            return {
                "symbol": symbol,
                "direction": window.frontrun_direction,
                "price_gap_pct": window.price_dislocation_pct,
                "lag_ms": window.latency_gap_ms,
                "estimated_profit_pct": window.estimated_profit_pct,
            }
        return None

    def emergency_liquidate_all(self) -> int:
        """Emergency panic button: closes all active virtual positions immediately."""
        open_positions = self.tracker.get_open_positions()
        count = 0
        for pos in open_positions:
            self.gateway.close_virtual_position(pos.position_id, pos.current_mark_price)
            count += 1
        logger.warning("EMERGENCY LIQUIDATE ALL EXECUTED. Closed %d positions.", count)
        return count
