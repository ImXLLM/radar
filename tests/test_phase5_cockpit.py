#!/usr/bin/env python3
"""
PHASE 5 TEST SUITE: KAIROS-SOLO v0.5.0-BETA
Validates:
1. Telegram Bot command authorization (allows Commander ID, rejects rogue IDs).
2. In-place live editing dashboard payload generator & inline control callbacks.
3. TRAPPED-WHALE FADE INVERSION: Verifies immediate FADE counter-trade signal when whale buffer <= 2.0%.
4. Autopilot mode hot-swapping and virtual margin ledger trade settlement.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.types import (
    NormalizedTradeEvent,
    TargetEntity,
    ProtocolType,
    AssetCategory,
    TradeSide,
)
from src.core.solo_runtime import SoloLiveRuntime
from src.telegram.cockpit_bot import CockpitBotDaemon
from src.ledger.vault import VirtualMarginLedger, PositionTracker, ExecutionGateway


def test_phase5_cockpit_suite():
    print("\n" + "=" * 72)
    print("   🏛️ KAIROS-SOLO v0.5.0-BETA // PHASE 5 COCKPIT & RUNTIME VERIFICATION")
    print("=" * 72)

    test_db = "/tmp/test_phase5_vault.db"
    if os.path.exists(test_db):
        os.remove(test_db)

    ledger = VirtualMarginLedger(db_path=test_db)
    tracker = PositionTracker(db_path=test_db)
    gateway = ExecutionGateway(ledger, tracker)
    runtime = SoloLiveRuntime(ledger=ledger, tracker=tracker, gateway=gateway)

    commander_chat_id = "987654321"
    bot_daemon = CockpitBotDaemon(
        bot_token="MOCK_BOT_TOKEN",
        commander_chat_id=commander_chat_id,
        runtime=runtime,
    )

    # 1. Commander Authorization Invariant
    print("[1/4] Testing Commander Chat ID Authorization Guard...")
    assert bot_daemon.is_commander(987654321) == True
    assert bot_daemon.is_commander("987654321") == True
    assert bot_daemon.is_commander(123456789) == False
    assert bot_daemon.is_commander("rogue_user") == False
    print("      Commander ID 987654321: Authorized [PASS]")
    print("      Rogue IDs: Rejected Cleanly [PASS]")

    # 2. In-Place Live Editing Dashboard Payload
    print("[2/4] Testing In-Place Master Status Dashboard Generator...")
    payload = bot_daemon.generate_dashboard_payload()
    assert "KAIROS-SOLO // COMMANDER LIVE COCKPIT" in payload["text"]
    assert "Virtual Balance:" in payload["text"]
    assert "$100.00 USD" in payload["text"]
    assert "reply_markup" in payload
    # Now includes WebApp button row as row 1
    assert len(payload["reply_markup"]["inline_keyboard"]) >= 2
    assert any("web_app" in btn for row in payload["reply_markup"]["inline_keyboard"] for btn in row)
    print("      Master Pinned Card payload generated with inline controls [PASS]")

    # 3. TRAPPED WHALE RECTIFICATION & FADE INVERSION
    print("[3/4] Testing Trapped Whale FADE Inversion (buffer <= 2.0%)...")
    # Simulate whale Long with high leverage nearing liquidation
    whale_event = NormalizedTradeEvent(
        entity=TargetEntity("0x8dd93b73dcd9a1d5501d54724f3a477e983117b4", "Ostium Whale", "Trapped"),
        protocol=ProtocolType.GTRADE,
        category=AssetCategory.COMMODITY,
        symbol="XAUUSD",
        side=TradeSide.LONG,
        size_usd=1500000.0,
        price=2742.50,
        leverage=100.0,  # Maintenance margin will result in buffer <= 2%
    )

    eval_res = runtime.evaluate_whale_signal(whale_event)
    assert eval_res["is_trapped_fade"] == True
    assert eval_res["action"] == "FADE"
    assert eval_res["direction"] == "SHORT"  # Whale went LONG -> KAIROS counter-trades SHORT
    print(f"      Trapped Long Whale detected! FADE Inversion triggered: Action={eval_res['action']}, Direction={eval_res['direction']} [PASS]")

    # 4. Autopilot Toggle & Virtual Trade Settlement
    print("[4/4] Testing Autopilot Mode Toggle and Virtual Ledger Settlement...")
    assert runtime.autopilot == False
    runtime.toggle_autopilot()
    assert runtime.autopilot == True
    assert gateway.mode == "AUTOPILOT"
    print(f"      Autopilot toggled to: {runtime.autopilot} [PASS]")

    # Execute trade under Autopilot
    auto_res = runtime.evaluate_whale_signal(whale_event)
    assert auto_res["executed_position"] is not None
    opened_pos = auto_res["executed_position"]
    assert opened_pos.symbol == "XAUUSD"
    assert opened_pos.side == "SHORT"
    assert opened_pos.margin_allocated == 10.00
    print(f"      Virtual Position opened: {opened_pos.position_id} {opened_pos.symbol} {opened_pos.side} @ ${opened_pos.entry_price:.2f} [PASS]")

    # Simulate price drop to $2,735.00 (+0.27% drop * 20x for SHORT = +5.4% gain) and settle
    closed_pos = gateway.close_virtual_position(opened_pos.position_id, 2735.00)
    assert closed_pos is not None
    assert closed_pos.pnl_usd > 0.0
    settled_state = ledger.get_account_state()
    assert settled_state["balance_usd"] > 100.00
    print(f"      Position Settled: Realized PnL +${closed_pos.pnl_usd:.2f} | New Wallet Balance: ${settled_state['balance_usd']:.2f} [PASS]")

    if os.path.exists(test_db):
        os.remove(test_db)

    print("=" * 72)
    print("   ALL KAIROS-SOLO PHASE 5 INVARIANTS VERIFIED (100% PASS)")
    print("=" * 72 + "\n")


if __name__ == "__main__":
    test_phase5_cockpit_suite()
