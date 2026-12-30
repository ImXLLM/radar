from dataclasses import dataclass
from typing import Optional
from src.core.types import NormalizedTradeEvent, TargetEntity, ProtocolType, AssetCategory, TradeSide


@dataclass
class CabalSnipeSignal:
    token_address: str
    symbol: str
    market_cap_usd: float
    cabal_wallet_address: str
    cabal_handle: str
    win_rate_pct: float
    entry_price_usd: float
    virtual_allocation_usd: float = 5.00


def build_cabal_trade_event(snipe: CabalSnipeSignal) -> NormalizedTradeEvent:
    """Normalizes a verified Cabal snipe into the central EventBus format."""
    entity = TargetEntity(
        address=snipe.cabal_wallet_address,
        handle=f"{snipe.cabal_handle} [SOL CABAL]",
        niche="Solana Block-0 & Insider Sniper",
    )
    return NormalizedTradeEvent(
        entity=entity,
        protocol=ProtocolType.SOLANA,
        category=AssetCategory.CRYPTO,
        symbol=f"{snipe.symbol}/SOL",
        side=TradeSide.LONG,
        size_usd=snipe.virtual_allocation_usd,
        price=snipe.entry_price_usd,
        leverage=1.0,
        collateral_usd=snipe.virtual_allocation_usd,
    )
