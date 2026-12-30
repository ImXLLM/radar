import time
from dataclasses import dataclass
from typing import Optional, Dict, Any
from src.core.types import NormalizedTradeEvent, TargetEntity, ProtocolType, AssetCategory, TradeSide


@dataclass
class BasisSpikeOpportunity:
    symbol: str
    l1_funding_apr: float
    gtrade_borrow_apr: float
    basis_spread_apr: float
    action: str  # "ARBITRAGE_CARRY"
    recommended_position: str  # e.g., "SHORT L1 PERP + LONG SYNTHETIC CARRY"
    actionable: bool


class BasisMonitor:
    """
    Perp Basis & Funding Carry Monitor.
    Monitors annualized funding and borrow rates across Hyperliquid L1 and Arbitrum gTrade contracts.
    Flags abnormal funding spikes (>= 100% APR) suitable for delta-neutral basis carry.
    """

    MIN_ANNUAL_SPREAD_APR = 100.0

    @classmethod
    def evaluate_spread(
        cls,
        symbol: str,
        l1_funding_apr: float,
        gtrade_borrow_apr: float = 12.0,
    ) -> Optional[BasisSpikeOpportunity]:
        spread = abs(l1_funding_apr - gtrade_borrow_apr)
        if spread < cls.MIN_ANNUAL_SPREAD_APR:
            return None

        if l1_funding_apr > gtrade_borrow_apr:
            rec = f"SHORT {symbol} L1 PERP + LONG {symbol} SPOT/SYNTHETIC (Receive {l1_funding_apr:.0f}% APR)"
        else:
            rec = f"LONG {symbol} L1 PERP + SHORT {symbol} SPOT/SYNTHETIC (Receive {gtrade_borrow_apr:.0f}% APR)"

        return BasisSpikeOpportunity(
            symbol=symbol,
            l1_funding_apr=l1_funding_apr,
            gtrade_borrow_apr=gtrade_borrow_apr,
            basis_spread_apr=round(spread, 1),
            action="ARBITRAGE_CARRY",
            recommended_position=rec,
            actionable=True,
        )

    @classmethod
    def build_carry_event(cls, opp: BasisSpikeOpportunity, notional_usd: float = 10000.0) -> NormalizedTradeEvent:
        entity = TargetEntity(
            address="0x000000000000000000000000000000000000beef",
            handle="Mechanical Basis Engine",
            niche="Delta-Neutral Funding Rate Carry",
        )
        return NormalizedTradeEvent(
            entity=entity,
            protocol=ProtocolType.GTRADE,
            category=AssetCategory.CRYPTO,
            symbol=opp.symbol,
            side=TradeSide.LONG,
            size_usd=notional_usd,
            price=0.0,
            leverage=1.0,
            collateral_usd=notional_usd,
        )
