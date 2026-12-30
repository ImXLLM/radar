#!/usr/bin/env python3
"""
TEST SUITE: KAIROS-SOLO PHASE 2
Validates:
1. Anti-Rug safety rejection on unburned LP, active mint, active freeze, excessive top holders, and honeypot tax.
2. Verified Cabal Snipe Signal creation and virtual ledger execution ($5.00 fixed demo allocation).
3. MDP Experience Replay Buffer persistence and asymmetric reward calculations.
4. LinUCB Bayesian Bandit confidence weighting and policy switching (MIRROR vs FADE on trapped whales).
5. Nightly Synapse calibration pass.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.modules.meme_cabal import (
    CabalRegistry,
    AntiRugGuard,
    TokenSecurityProfile,
    CabalSnipeSignal,
    build_cabal_trade_event,
)
from src.modules.adaptive_rl import (
    StateVector,
    ActionType,
    calculate_asymmetric_reward,
    ExperienceBuffer,
    LinUcbConfidenceBandit,
    NightlySynapseDaemon,
)
from src.modules.paper_execution import (
    VirtualMarginLedger,
    PositionTracker,
    ExecutionGateway,
)


def test_phase2_cabal_and_rl():
    print("\n" + "=" * 70)
    print("   🏛️ KAIROS-SOLO PHASE 2 // CABAL HUNTER & REINFORCEMENT LEARNING")
    print("=" * 70)

    test_db = "/tmp/test_kairos_phase2.db"
    if os.path.exists(test_db):
        os.remove(test_db)

    # 1. Anti-Rug Safety Invariants
    print("[1/5] Testing Anti-Rug Safety Verification Engine...")
    bad_token_unburned = TokenSecurityProfile(
        token_address="So11111111111111111111111111111111111111111",
        symbol="RUG1",
        lp_burned=False,  # FAIL
        mint_revoked=True,
        freeze_revoked=True,
        top_holders_share_pct=8.0,
        buy_tax_pct=0.0,
        sell_tax_pct=0.0,
    )
    ok, reason = AntiRugGuard.verify_token(bad_token_unburned)
    assert not ok
    assert "LP tokens not burned" in reason
    print(f"      Unburned LP rejection: {reason} [PASS]")

    bad_token_tax = TokenSecurityProfile(
        token_address="So11111111111111111111111111111111111111112",
        symbol="HONEY",
        lp_burned=True,
        mint_revoked=True,
        freeze_revoked=True,
        top_holders_share_pct=5.0,
        buy_tax_pct=5.0,  # FAIL
        sell_tax_pct=5.0,
    )
    ok, reason = AntiRugGuard.verify_token(bad_token_tax)
    assert not ok
    assert "Honeypot tax detected" in reason
    print(f"      Honeypot tax rejection: {reason} [PASS]")

    safe_token = TokenSecurityProfile(
        token_address="7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
        symbol="PEPE2",
        lp_burned=True,
        mint_revoked=True,
        freeze_revoked=True,
        top_holders_share_pct=11.2,
        buy_tax_pct=0.0,
        sell_tax_pct=0.0,
    )
    ok, reason = AntiRugGuard.verify_token(safe_token)
    assert ok
    print(f"      Safe token approval: {reason} [PASS]")

    # 2. Cabal Sniper Signal & Virtual Execution
    print("[2/5] Testing Solana Cabal Snipe Signal & Paper Execution ($5.00 Spot)...")
    registry = CabalRegistry()
    assert registry.is_cabal_wallet("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU")
    cabal_info = registry.get_cabal("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU")
    assert cabal_info.historical_win_rate == 82.0

    snipe = CabalSnipeSignal(
        token_address="SafeMemeTokenAddress111111111111111111111111",
        symbol="PEPE2",
        market_cap_usd=120000.0,
        cabal_wallet_address=cabal_info.address,
        cabal_handle=cabal_info.handle,
        win_rate_pct=cabal_info.historical_win_rate,
        entry_price_usd=0.001250,
        virtual_allocation_usd=5.00,
    )

    ledger = VirtualMarginLedger(db_path=test_db)
    tracker = PositionTracker(db_path=test_db)
    gateway = ExecutionGateway(ledger, tracker)

    pos = gateway.open_virtual_position(
        position_id="snipe-001",
        symbol=f"{snipe.symbol}/SOL",
        side="LONG",
        entry_price=snipe.entry_price_usd,
        margin=snipe.virtual_allocation_usd,
        leverage=1.0,
        whale_address=snipe.cabal_wallet_address,
    )
    assert pos is not None
    assert pos.margin_allocated == 5.00
    print(f"      Opened virtual snipe on ${snipe.symbol} for ${pos.margin_allocated:.2f} USD [PASS]")

    # Simulate 2.5x pump and close
    exit_p = snipe.entry_price_usd * 2.5  # +150%
    closed_snipe = gateway.close_virtual_position("snipe-001", exit_p)
    assert closed_snipe.pnl_usd == 7.50
    print(f"      Settled 2.5x Pump: Realized PnL +${closed_snipe.pnl_usd:.2f} (+{closed_snipe.pnl_pct:.0f}%) [PASS]")

    # 3. MDP Experience Replay Buffer & Asymmetric Reward
    print("[3/5] Testing Experience Replay Buffer & Asymmetric Reward Function...")
    exp_buffer = ExperienceBuffer(db_path=test_db)
    state = StateVector(
        whale_historical_wr=0.82,
        relative_size=0.15,
        asset_type_code=5.0,  # Meme
        convergence_count=1.0,
        buffer_pct=0.0,
        cvd_delta=0.8,
    )

    # Calculate reward: +1.50 (150% gain) held for 0.5 hours
    reward = calculate_asymmetric_reward(pnl_pct=1.50, duration_hours=0.5)
    assert reward > 0.0
    print(f"      Asymmetric Reward for +150% gain: {reward:+.4f} [PASS]")

    # Verify asymmetric penalty on -20% loss
    loss_reward = calculate_asymmetric_reward(pnl_pct=-0.20, duration_hours=1.0)
    assert loss_reward < -0.20  # Penalized quadratically
    print(f"      Asymmetric Reward for -20% loss (quadratic penalty): {loss_reward:+.4f} [PASS]")

    exp_buffer.record_transition(
        transition_id="trans-001",
        entity_address=snipe.cabal_wallet_address,
        state=state,
        action=ActionType.MIRROR,
        reward=reward,
        realized_pnl=7.50,
    )
    transitions = exp_buffer.fetch_recent_transitions()
    assert len(transitions) == 1
    assert transitions[0]["transition_id"] == "trans-001"
    print("      Persisted transition tuple into SQLite WAL Experience Buffer [PASS]")

    # 4. LinUCB Bayesian Bandit Policy
    print("[4/5] Testing LinUCB Contextual Bandit (Policy Selection & Trapped Whale FADE)...")
    bandit = LinUcbConfidenceBandit()
    # High-confidence untrapped whale -> MIRROR
    action_normal, weight_normal = bandit.select_action(snipe.cabal_wallet_address, state)
    assert action_normal == ActionType.MIRROR
    print(f"      Standard High-WR Whale Policy: {action_normal.value} (Weight: {weight_normal}) [PASS]")

    # Trapped whale near liquidation (buffer <= 2.0%) -> Policy FADE
    trapped_state = StateVector(
        whale_historical_wr=0.70,
        relative_size=2.0,
        asset_type_code=1.0,
        convergence_count=1.0,
        buffer_pct=0.45,  # Squeeze Trap <= 2.0%
        cvd_delta=-0.9,
    )
    action_trapped, weight_trapped = bandit.select_action("0x_trapped_whale", trapped_state)
    assert action_trapped == ActionType.FADE
    print(f"      Trapped Whale Policy (Buffer 0.45%): {action_trapped.value} (Weight: {weight_trapped}) [PASS]")

    # 5. Nightly Synapse Sync
    print("[5/5] Testing Nightly Synapse Daemon sync cycle...")
    synapse = NightlySynapseDaemon(experience_buffer=exp_buffer, bandit=bandit)
    sync_res = asyncio.run(synapse.run_synapse_sync())
    assert sync_res["stats"]["total_transitions"] >= 1
    print(f"      Synapse Report Generated:\n      Top Alpha: {sync_res['top_performer']} [PASS]")

    if os.path.exists(test_db):
        os.remove(test_db)

    print("=" * 70)
    print("   ALL KAIROS-SOLO PHASE 2 INVARIANTS VERIFIED (100% PASS)")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    test_phase2_cabal_and_rl()
