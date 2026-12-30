from dataclasses import dataclass
from enum import Enum
from typing import List, Dict, Any
import random


class MarketRegime(str, Enum):
    BULL_TREND = "BULL TREND"
    CHOP_RANGE = "CHOP/RANGE"
    BEAR_CRASH = "BEAR CRASH"
    VOLATILITY_SHOCK = "VOLATILITY/SHOCK"


@dataclass
class RegimeConfig:
    regime: MarketRegime
    long_bias_prob: float
    volatility_mult: float
    convergence_freq: float
    trap_freq: float
    rugpull_ratio: float
    oracle_gap_freq: float


class AnnualEventFeeder:
    """
    Simulates 365 consecutive days (8,760 hours) across 4 distinct macro regimes:
    1. Days 1–90: Bull Trend
    2. Days 91–180: Low-Volatility Chop / Range
    3. Days 181–270: Cascading Bear Liquidation Crash
    4. Days 271–365: High-Volatility Macro Shock & Meme Mania
    """

    REGIMES = {
        1: RegimeConfig(MarketRegime.BULL_TREND, long_bias_prob=0.68, volatility_mult=1.0, convergence_freq=0.15, trap_freq=0.04, rugpull_ratio=0.65, oracle_gap_freq=0.03),
        2: RegimeConfig(MarketRegime.CHOP_RANGE, long_bias_prob=0.50, volatility_mult=0.6, convergence_freq=0.08, trap_freq=0.06, rugpull_ratio=0.70, oracle_gap_freq=0.02),
        3: RegimeConfig(MarketRegime.BEAR_CRASH, long_bias_prob=0.32, volatility_mult=1.6, convergence_freq=0.12, trap_freq=0.10, rugpull_ratio=0.80, oracle_gap_freq=0.04),
        4: RegimeConfig(MarketRegime.VOLATILITY_SHOCK, long_bias_prob=0.52, volatility_mult=1.8, convergence_freq=0.14, trap_freq=0.08, rugpull_ratio=0.75, oracle_gap_freq=0.05),
    }

    @classmethod
    def get_regime_for_day(cls, day: int) -> RegimeConfig:
        if day <= 90:
            return cls.REGIMES[1]
        elif day <= 180:
            return cls.REGIMES[2]
        elif day <= 270:
            return cls.REGIMES[3]
        else:
            return cls.REGIMES[4]

    @classmethod
    def get_month_for_day(cls, day: int) -> int:
        return min(12, max(1, (day - 1) // 30 + 1))
