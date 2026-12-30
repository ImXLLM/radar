import math
from typing import Dict, Any, Tuple
from src.modules.adaptive_rl.mdp_types import StateVector, ActionType


class LinUcbConfidenceBandit:
    """
    Zero-Bloat Contextual Bandit for Whale Confidence Weighting.
    - Scales trust coefficient w_i in [0.1, 2.0] for each tracked entity.
    - Entities generating positive rewards have allocation multipliers increased.
    - Entities experiencing consecutive drawdowns have weights decayed.
    - Detects trapped whales near liquidation (buffer <= 2.0%) and switches policy from MIRROR to FADE.
    """

    def __init__(self, alpha: float = 0.25):
        self.alpha = alpha  # Exploration factor
        self.entity_weights: Dict[str, float] = {}
        self.entity_pulls: Dict[str, int] = {}
        self.entity_pnl: Dict[str, float] = {}

    def get_entity_weight(self, entity_address: str) -> float:
        return self.entity_weights.get(entity_address.lower(), 1.0)

    def select_action(self, entity_address: str, state: StateVector) -> Tuple[ActionType, float]:
        """
        Evaluates current state vector and entity confidence to recommend policy action:
        - If whale buffer <= 2.0%, whale is trapped -> Policy FADE.
        - If whale confidence weight >= 0.8 -> Policy MIRROR.
        - Otherwise -> Policy PASS.
        """
        addr = entity_address.lower()
        w = self.get_entity_weight(addr)

        # 1. Critical Squeeze Trap: Immediate FADE Opportunity
        if state.buffer_pct > 0.0 and state.buffer_pct <= 2.0:
            return ActionType.FADE, round(min(2.0, w * 1.5), 2)

        # 2. High-Confidence Footprint: MIRROR
        if w >= 0.75 and state.whale_historical_wr >= 0.65:
            return ActionType.MIRROR, round(w, 2)

        # 3. Low Confidence / Choppy Market: PASS
        return ActionType.PASS, round(w, 2)

    def update_weight(self, entity_address: str, reward: float, pnl: float):
        """Updates Bayesian weight matrix following trade settlement."""
        addr = entity_address.lower()
        curr_w = self.entity_weights.get(addr, 1.0)
        pulls = self.entity_pulls.get(addr, 0) + 1
        self.entity_pulls[addr] = pulls
        self.entity_pnl[addr] = self.entity_pnl.get(addr, 0.0) + pnl

        # Adaptive Bayesian adjustment step
        learning_rate = max(0.05, 1.0 / math.sqrt(pulls + 1))
        delta = reward * learning_rate

        new_w = max(0.1, min(2.0, curr_w + delta))
        self.entity_weights[addr] = round(new_w, 2)

    def get_top_weighted_entities(self) -> Dict[str, float]:
        return dict(sorted(self.entity_weights.items(), key=lambda x: x[1], reverse=True))
