from dataclasses import dataclass
from enum import Enum
from typing import List


class ActionType(str, Enum):
    MIRROR = "MIRROR"  # Follow whale direction
    FADE = "FADE"      # Counter-trade trapped/near-liquidation whale
    PASS = "PASS"      # Skip low-confidence signal


@dataclass
class StateVector:
    """
    Continuous state representation S_t for RL Bayesian decision engine:
    [whale_wr, relative_size, asset_category_code, convergence_count, buffer_pct, cvd_delta]
    """
    whale_historical_wr: float  # e.g., 0.80
    relative_size: float        # Trade size / $1,000,000 normalized
    asset_type_code: float      # Crypto=1.0, Commodity=2.0, Index=3.0, Forex=4.0, Meme=5.0
    convergence_count: float    # Number of simultaneous whales
    buffer_pct: float           # Distance to liquidation % (e.g. 0.31)
    cvd_delta: float            # Delta volume direction (-1.0 to 1.0)

    def to_list(self) -> List[float]:
        return [
            self.whale_historical_wr,
            self.relative_size,
            self.asset_type_code,
            self.convergence_count,
            self.buffer_pct,
            self.cvd_delta,
        ]


def calculate_asymmetric_reward(pnl_pct: float, duration_hours: float) -> float:
    """
    Asymmetric Reward Function R_t:
    R_t = PnL_pct - 2.5 * (max(0, -PnL_pct))^2 - 0.05 * Delta_t_hours
    Penalizes drawdowns quadratically and punishes capital stagnation over time.
    """
    loss_penalty = 2.5 * (max(0.0, -pnl_pct) ** 2)
    time_decay_penalty = 0.05 * max(0.0, duration_hours)
    return round(pnl_pct - loss_penalty - time_decay_penalty, 4)
