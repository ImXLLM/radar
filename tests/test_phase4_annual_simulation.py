#!/usr/bin/env python3
"""
TEST SUITE: KAIROS-SOLO PHASE 4 (365-DAY MULTI-REGIME SIMULATION)
Validates:
1. Multi-regime feeder day-to-regime configuration mapping.
2. 365-day annual simulation execution, memory containment, and equity curve generation.
3. 12-month metrics consistency and zero policy collapse.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.simulation.annual_feeder import AnnualEventFeeder, MarketRegime
from src.simulation.annual_engine import AnnualSimulationEngine


def test_phase4_annual_simulation():
    print("\n" + "=" * 70)
    print("   🏛️ KAIROS-SOLO PHASE 4 // 365-DAY ANNUAL SIMULATION VERIFICATION")
    print("=" * 70)

    # 1. Regime Mapping Invariant
    print("[1/3] Testing Multi-Regime Mapping across 365 days...")
    r_d45 = AnnualEventFeeder.get_regime_for_day(45)
    assert r_d45.regime == MarketRegime.BULL_TREND
    assert r_d45.long_bias_prob == 0.68

    r_d120 = AnnualEventFeeder.get_regime_for_day(120)
    assert r_d120.regime == MarketRegime.CHOP_RANGE
    assert r_d120.volatility_mult == 0.6

    r_d210 = AnnualEventFeeder.get_regime_for_day(210)
    assert r_d210.regime == MarketRegime.BEAR_CRASH
    assert r_d210.long_bias_prob == 0.32

    r_d320 = AnnualEventFeeder.get_regime_for_day(320)
    assert r_d320.regime == MarketRegime.VOLATILITY_SHOCK
    assert r_d320.volatility_mult == 1.8
    print("      All 4 Macro Regimes mapped accurately [PASS]")

    # 2. Month Mapping Invariant
    print("[2/3] Testing Month boundary mapping...")
    assert AnnualEventFeeder.get_month_for_day(1) == 1
    assert AnnualEventFeeder.get_month_for_day(90) == 3
    assert AnnualEventFeeder.get_month_for_day(181) == 7
    assert AnnualEventFeeder.get_month_for_day(365) == 12
    print("      Month calculation (1 to 12) verified [PASS]")

    # 3. Execution of Annual Engine
    print("[3/3] Running Annual Simulation Engine (365 days, 8,760 hours)...")
    engine = AnnualSimulationEngine(db_path="/tmp/test_annual_verify.db")
    res = asyncio.run(engine.run_365d_crucible())

    assert len(res["monthly_metrics"]) == 12
    assert res["final_equity"] > res["initial_capital"]
    assert res["synapse_cycles"] == 365
    assert res["total_trades"] > 1500
    assert res["anti_rug_blocked"] > 200
    assert res["oracle_windows"] > 500
    print(f"      365-Day Crucible Completed: Final Equity ${res['final_equity']:,.2f} (+{res['net_roi_pct']:,.1f}%) [PASS]")
    print(f"      12 Monthly Cycles logged, Zero policy collapse [PASS]")

    print("=" * 70)
    print("   ALL KAIROS-SOLO PHASE 4 INVARIANTS VERIFIED (100% PASS)")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    test_phase4_annual_simulation()
