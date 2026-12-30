#!/usr/bin/env python3
"""
TEST SUITE: KAIROS-SOLO PHASE 3 (LATENCY EDGE & 30-DAY BACKTESTING)
Validates:
1. Oracle gap probe dislocation detection (time in [500ms, 2500ms], price delta >= 0.15%).
2. Basis monitor funding carry spike detection (>= 100% APR spread).
3. 30-Day simulation replay integrity and metrics calculation.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.modules.latency_edge import OracleGapProbe, BasisMonitor
from src.simulation.event_replay_bus import EventReplayBus


def test_latency_edge_and_backtest():
    print("\n" + "=" * 70)
    print("   🏛️ KAIROS-SOLO PHASE 3 // MECHANICAL EDGE & SIMULATION VERIFICATION")
    print("=" * 70)

    # 1. Oracle Gap Probe Test
    print("[1/3] Testing Oracle Latency Gap Probe...")
    now_ms = 1700000000000
    # Normal in-sync oracle (no dislocation)
    window_normal = OracleGapProbe.evaluate_gap(
        symbol="XAUUSD",
        l1_price=2742.00,
        l1_timestamp_ms=now_ms,
        oracle_price=2742.10,
        oracle_timestamp_ms=now_ms + 200,
    )
    assert window_normal is None
    print("      Normal in-sync oracle: Passed (no false positive) [PASS]")

    # Dislocated oracle: 1200ms lag, 0.20% price gap
    window_dislocated = OracleGapProbe.evaluate_gap(
        symbol="XAUUSD",
        l1_price=2745.50,
        l1_timestamp_ms=now_ms,
        oracle_price=2740.00,
        oracle_timestamp_ms=now_ms + 1200,
    )
    assert window_dislocated is not None
    assert window_dislocated.actionable is True
    assert window_dislocated.frontrun_direction == "LONG"
    print(f"      Dislocation caught: {window_dislocated.price_dislocation_pct}% gap, 1200ms lag -> {window_dislocated.frontrun_direction} [PASS]")

    # 2. Basis Monitor Test
    print("[2/3] Testing Basis & Funding Carry Monitor...")
    carry_normal = BasisMonitor.evaluate_spread("BTC", l1_funding_apr=25.0, gtrade_borrow_apr=12.0)
    assert carry_normal is None
    print("      Normal funding (25% vs 12%): Passed (no false positive) [PASS]")

    carry_spike = BasisMonitor.evaluate_spread("BTC", l1_funding_apr=145.0, gtrade_borrow_apr=12.0)
    assert carry_spike is not None
    assert carry_spike.basis_spread_apr == 133.0
    print(f"      Funding spike caught: {carry_spike.basis_spread_apr}% APR spread -> {carry_spike.action} [PASS]")

    # 3. Quick 3-Day Simulation Verification
    print("[3/3] Running Event Replay Bus verification...")
    replay_bus = EventReplayBus(test_db_path="/tmp/test_mini_replay.db")
    res = asyncio.run(replay_bus.run_30d_simulation())
    assert res["total_trades"] > 1000
    assert res["final_equity"] > res["initial_capital"]
    assert res["profit_factor"] > 1.0
    print(f"      Replay executed: {res['total_trades']} trades, Final Equity: ${res['final_equity']:.2f} (WR: {res['win_rate']}%) [PASS]")

    print("=" * 70)
    print("   ALL KAIROS-SOLO PHASE 3 INVARIANTS VERIFIED (100% PASS)")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    test_latency_edge_and_backtest()
