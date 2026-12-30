import time
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class OracleDislocationWindow:
    symbol: str
    l1_timestamp_ms: int
    oracle_timestamp_ms: int
    latency_gap_ms: int
    l1_price: float
    oracle_price: float
    price_dislocation_pct: float
    frontrun_direction: str  # "LONG" if l1_price > oracle_price else "SHORT"
    estimated_profit_pct: float
    actionable: bool


class OracleGapProbe:
    """
    Mechanical Oracle Dislocation & Latency Gap Probe.
    Compares L1 Tendermint WebSocket execution timestamps against Arbitrum
    Chainlink/Pyth on-chain oracle updates emitted on gTrade Diamond (0xFF162c694eAA571f685030649814282eA457f169).
    Flags actionable dislocation windows: Delta_t in [500ms, 2500ms] and |Delta_P| >= 0.15%.
    """

    MIN_LATENCY_MS = 500
    MAX_LATENCY_MS = 2500
    MIN_PRICE_DISLOCATION_PCT = 0.15

    @classmethod
    def evaluate_gap(
        cls,
        symbol: str,
        l1_price: float,
        l1_timestamp_ms: int,
        oracle_price: float,
        oracle_timestamp_ms: int,
    ) -> Optional[OracleDislocationWindow]:
        latency_gap = abs(oracle_timestamp_ms - l1_timestamp_ms)
        if l1_price <= 0 or oracle_price <= 0:
            return None

        price_delta_pct = abs(l1_price - oracle_price) / oracle_price * 100.0

        is_time_favorable = cls.MIN_LATENCY_MS <= latency_gap <= cls.MAX_LATENCY_MS
        is_price_favorable = price_delta_pct >= cls.MIN_PRICE_DISLOCATION_PCT

        direction = "LONG" if l1_price > oracle_price else "SHORT"
        actionable = is_time_favorable and is_price_favorable

        if not actionable:
            return None

        # Estimated net front-run profit after protocol gas & execution fees (~0.04%)
        net_profit_est = max(0.0, price_delta_pct - 0.04)

        return OracleDislocationWindow(
            symbol=symbol,
            l1_timestamp_ms=l1_timestamp_ms,
            oracle_timestamp_ms=oracle_timestamp_ms,
            latency_gap_ms=latency_gap,
            l1_price=l1_price,
            oracle_price=oracle_price,
            price_dislocation_pct=round(price_delta_pct, 3),
            frontrun_direction=direction,
            estimated_profit_pct=round(net_profit_est, 3),
            actionable=True,
        )
