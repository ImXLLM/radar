from enum import Enum
from dataclasses import dataclass
from typing import Optional


class ProtocolType(str, Enum):
    HYPERLIQUID = "HYPERLIQUID"
    GTRADE = "GTRADE"
    OSTIUM = "OSTIUM"


class AssetCategory(str, Enum):
    COMMODITY = "COMMODITY"
    INDEX = "INDEX"
    CRYPTO = "CRYPTO"
    FOREX = "FOREX"


class TradeSide(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class TargetEntity:
    address: str
    handle: str
    niche: str


@dataclass(frozen=True, slots=True)
class NormalizedTradeEvent:
    entity: TargetEntity
    protocol: ProtocolType
    category: AssetCategory
    symbol: str
    side: TradeSide
    size_usd: float
    price: float
    leverage: float
    collateral_usd: Optional[float] = None
    realized_pnl_usd: Optional[float] = None
    tx_hash: Optional[str] = None
