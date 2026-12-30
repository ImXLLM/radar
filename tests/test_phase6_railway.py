#!/usr/bin/env python3
"""
PHASE 6 TEST SUITE: KAIROS-SOLO v1.0.0-RC1 (RAILWAY CLOUD-NATIVE)
Validates:
1. Railway configuration files integrity (Dockerfile, Procfile, railway.json exist and parse).
2. Multi-RPC circuit breaker failover pool rotation upon simulated endpoint drops.
3. Nightly Daily Dossier card generation and metrics payload.
4. Memory Bounded Guard enforcement (strictly <= 200MB threshold).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.resilience import RpcCircuitBreaker, MemoryBoundedGuard
from src.reporting.daily_dossier import DailyDossierDispatcher
from src.ledger.vault import VirtualMarginLedger, PositionTracker


def test_phase6_railway_suite():
    print("\n" + "=" * 74)
    print("   🏛️ KAIROS-SOLO v1.0.0-RC1 // PHASE 6 RAILWAY CLOUD-NATIVE TESTS")
    print("=" * 74)

    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # 1. Railway Configuration Integrity
    print("[1/4] Testing Railway Cloud Configuration Artifacts...")
    dockerfile_path = os.path.join(root_dir, "Dockerfile")
    procfile_path = os.path.join(root_dir, "Procfile")
    railway_json_path = os.path.join(root_dir, "railway.json")

    assert os.path.exists(dockerfile_path), "Dockerfile missing"
    assert os.path.exists(procfile_path), "Procfile missing"
    assert os.path.exists(railway_json_path), "railway.json missing"

    with open(procfile_path) as f:
        p_content = f.read()
        assert "scripts/run_solo_cockpit.py" in p_content

    with open(railway_json_path) as f:
        r_conf = json.load(f)
        assert r_conf["deploy"]["restartPolicyType"] == "ON_FAILURE"
        assert r_conf["deploy"]["restartPolicyMaxRetries"] == 10

    print("      Dockerfile, Procfile, and railway.json verified [PASS]")

    # 2. Multi-RPC Failover Pool Rotation
    print("[2/4] Testing Multi-RPC Circuit Breaker Rotation...")
    breaker = RpcCircuitBreaker()
    primary_rpc = breaker.current_rpc
    assert primary_rpc == "https://arbitrum.drpc.org"

    # Trigger rotation on failure
    breaker.rotate_to_next("Simulated HTTP 429 Rate Limit")
    secondary_rpc = breaker.current_rpc
    assert secondary_rpc == "https://arbitrum-one-rpc.publicnode.com"
    assert secondary_rpc != primary_rpc

    breaker.rotate_to_next("Simulated Timeout > 1500ms")
    fallback_rpc = breaker.current_rpc
    assert fallback_rpc == "https://rpc.ankr.com/arbitrum"

    # Full wrap-around rotation
    breaker.rotate_to_next("Pool exhausted wrap-around")
    assert breaker.current_rpc == primary_rpc
    print("      Multi-RPC failover pool rotation verified across all 3 endpoints [PASS]")

    # 3. Nightly Executive Dossier Formatting
    print("[3/4] Testing Nightly Executive Dossier Card Generator...")
    test_db = "/tmp/test_phase6_dossier.db"
    if os.path.exists(test_db):
        os.remove(test_db)

    ledger = VirtualMarginLedger(db_path=test_db)
    tracker = PositionTracker(db_path=test_db)
    dispatcher = DailyDossierDispatcher(
        bot_token="MOCK_TOKEN",
        commander_chat_id="987654321",
        ledger=ledger,
        tracker=tracker,
    )

    payload = dispatcher.build_dossier_payload(anti_rug_blocked=14, oracle_snipes=8, trapped_fades=5)
    assert "NIGHTLY EXECUTIVE DOSSIER" in payload["text"]
    assert "$100.00 USD" in payload["text"]
    assert "Trapped-Whale FADEs:</b>  5" in payload["text"]
    assert "Oracle Latency Snipes:</b> 8" in payload["text"]
    assert "Catastrophic Rugs Saved:</b> 14" in payload["text"]
    print("      Nightly Dossier formatted cleanly for Commander chat [PASS]")

    if os.path.exists(test_db):
        os.remove(test_db)

    # 4. Memory Bounded Guard Check
    print("[4/4] Testing Container Memory Bounded Guard (<= 200MB SLA)...")
    ram_mb = MemoryBoundedGuard.get_memory_usage_mb()
    assert MemoryBoundedGuard.is_within_limits(), f"RAM usage ({ram_mb:.1f}MB) exceeds 200MB!"
    print(f"      Resident memory usage: {ram_mb:.1f} MB <= 200.0 MB threshold [PASS]")

    print("=" * 74)
    print("   ALL KAIROS-SOLO PHASE 6 INVARIANTS VERIFIED (100% PASS)")
    print("=" * 74 + "\n")


if __name__ == "__main__":
    test_phase6_railway_suite()
