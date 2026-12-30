import pytest
import os
import sqlite3
import asyncio
from src.ledger.precise_math import PreciseMath, MICRO_SCALE
from src.ledger.atomic_fence import ConsumedSignalAtomicFence
from src.core.quality_ladder import DynamicQualityLadder, ExecutionTier
from src.telegram.outbox import AdaptiveTokenOutbox
from src.ingestion.native_decoder import NativeEVMDecoder, TOPIC0_ERC20_TRANSFER
from src.brain.warm_start import BayesianWarmStartBandit
from src.modules.adaptive_rl.mdp_types import StateVector, ActionType
from src.modules.paper_execution.virtual_ledger import VirtualMarginLedger


def test_precise_math_zero_float():
    """Test 1: Verify PreciseMath zero-float integer math matches IEEE values without rounding leakage."""
    # 100.00 USD -> 100_000_000 micro-USDT
    assert PreciseMath.to_micro(100.00) == 100_000_000
    assert PreciseMath.to_micro("100.00") == 100_000_000
    assert PreciseMath.to_micro(0.55) == 550_000

    # Back conversion
    assert PreciseMath.from_micro(100_000_000) == 100.0
    assert PreciseMath.format_usd(100_550_000) == "$100.55"

    # Micro PnL test: Long $10 position, entry $2000, exit $2100 -> +5% = +$0.50
    size_micro = PreciseMath.to_micro(10.00)
    entry_micro = PreciseMath.to_micro(2000.00)
    exit_micro = PreciseMath.to_micro(2100.00)
    pnl_micro = PreciseMath.calculate_pnl(entry_micro, exit_micro, size_micro, is_long=True)

    expected_pnl_micro = PreciseMath.to_micro(0.50)
    assert pnl_micro == expected_pnl_micro


def test_virtual_ledger_with_precise_math(tmp_path):
    """Test 1B: Verify VirtualMarginLedger operates with integer micro-units without float drift."""
    test_db = str(tmp_path / "test_vault.db")
    ledger = VirtualMarginLedger(db_path=test_db)

    state = ledger.get_account_state()
    assert state["balance_usd"] == 100.00
    assert state["free_margin"] == 100.00

    # Allocate $20 margin
    ok = ledger.allocate_margin(20.00)
    assert ok is True
    state_after_alloc = ledger.get_account_state()
    assert state_after_alloc["used_margin"] == 20.00
    assert state_after_alloc["free_margin"] == 80.00

    # Settle +$0.55 PnL
    ledger.release_margin_and_settle(allocated_margin=20.00, realized_pnl=0.55)
    state_final = ledger.get_account_state()
    assert state_final["balance_usd"] == 100.55
    assert state_final["used_margin"] == 0.00
    assert state_final["free_margin"] == 100.55


def test_consumed_tx_atomic_fence(tmp_path):
    """Test 2: Verify ConsumedTxAtomicFence blocks duplicate signal execution atomically."""
    test_db = str(tmp_path / "test_fence.db")
    fence = ConsumedSignalAtomicFence(db_path=test_db)

    sig_hash = "0x4a72bf89c19b22e176da39"

    # First consumption must succeed
    first = fence.try_consume(sig_hash, source="WhaleTracker")
    assert first is True

    # Duplicate consumption must be rejected fail-closed
    duplicate = fence.try_consume(sig_hash, source="WebSocketReplay")
    assert duplicate is False

    assert fence.is_consumed(sig_hash) is True


def test_dynamic_quality_ladder():
    """Test 3: Verify DynamicQualityLadder steps down execution tiers and triggers GC under simulated memory spikes."""
    ladder = DynamicQualityLadder(ram_limit_mb=200.0)

    # Low RAM & Low Latency -> Optimal
    t0 = ladder.evaluate(rpc_latency_ms=120.0, force_ram_mb=85.0)
    assert t0 == ExecutionTier.OPTIMAL
    assert ladder.telegram_refresh_interval == 1.0

    # Elevated RAM (140MB) -> Nominal
    t1 = ladder.evaluate(rpc_latency_ms=350.0, force_ram_mb=140.0)
    assert t1 == ExecutionTier.NOMINAL
    assert ladder.telegram_refresh_interval == 3.0

    # Memory pressure (170MB) -> Throttled
    t2 = ladder.evaluate(rpc_latency_ms=1200.0, force_ram_mb=170.0)
    assert t2 == ExecutionTier.THROTTLED
    assert ladder.telegram_refresh_interval == 5.0

    # Critical survival (190MB) -> Survival (< 200MB hard limit safeguard)
    t3 = ladder.evaluate(rpc_latency_ms=1500.0, force_ram_mb=190.0)
    assert t3 == ExecutionTier.SURVIVAL
    assert ladder.telegram_refresh_interval == 8.0


def test_adaptive_token_outbox_retry_after():
    """Test 4: Verify AdaptiveTokenOutbox catches simulated 429 rate limit exceptions and applies jittered backoff."""
    outbox = AdaptiveTokenOutbox(rate_limit_per_sec=100.0, bucket_capacity=10.0)

    call_count = 0

    class MockTelegramRetryAfter(Exception):
        def __init__(self, retry_after: float):
            self.retry_after = retry_after
            super().__init__(f"Flood control exceeded. Retry in {retry_after} seconds")

    async def mock_api_call():
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise MockTelegramRetryAfter(0.05)  # Fast simulated 50ms retry
        return "DISPATCH_OK"

    res = asyncio.run(outbox.execute_safe(mock_api_call))
    assert res == "DISPATCH_OK"
    assert call_count == 2


def test_native_evm_decoder():
    """Test 5: Verify NativeEVMDecoder correctly decodes raw ERC20 Transfer logs without external Web3 dependencies."""
    decoder = NativeEVMDecoder()

    # Padded addresses
    from_raw = "0x00000000000000000000000038642007bbfbdb4f151baabfc9cf333085413687"
    to_raw = "0x000000000000000000000000fd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"
    # 35.00 USDT in micro-units = 35_000_000 = 0x2160ec0
    data_hex = "0x0000000000000000000000000000000000000000000000000000000002160ec0"

    topics = [TOPIC0_ERC20_TRANSFER, from_raw, to_raw]
    event = decoder.decode_erc20_transfer(topics, data_hex)

    assert event is not None
    assert event["event"] == "Transfer"
    assert event["from"] == "0x38642007bbfbdb4f151baabfc9cf333085413687"
    assert event["to"] == "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"
    assert event["value_usdt_micro"] == 35_000_000
    assert PreciseMath.from_micro(event["value_usdt_micro"]) == 35.00


def test_linucb_bayesian_warm_start():
    """Test 6: Verify LinUCB Warm-Start matrix A is positive-definite and non-singular."""
    bandit = BayesianWarmStartBandit(dimension=5, lambda_reg=1.0)

    assert bandit.is_positive_definite() is True

    # Test Trapped Whale Squeeze regime (buffer <= 2.0%) -> Forces FADE
    trapped_state = StateVector(
        whale_historical_wr=0.72,
        relative_size=3.5,
        asset_type_code=1.0,
        convergence_count=2.0,
        buffer_pct=1.5,
        cvd_delta=150.0,
    )
    action, mult = bandit.select_action("0xWhaleEntity1", trapped_state)
    assert action == ActionType.FADE
    assert mult > 1.0

    # Test Normal High Conviction regime -> MIRROR
    normal_state = StateVector(
        whale_historical_wr=0.75,
        relative_size=2.0,
        asset_type_code=1.0,
        convergence_count=3.0,
        buffer_pct=25.0,
        cvd_delta=200.0,
    )
    action_normal, _ = bandit.select_action("0xWhaleEntity1", normal_state)
    assert action_normal == ActionType.MIRROR
