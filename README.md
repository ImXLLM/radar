# KAIROS-SOLO // Sovereign Commander Live Cockpit (v0.5.0-BETA)

A zero-touch, institutional-grade quantitative intelligence terminal engineered exclusively for the solo Commander.

---

## Architecture Highlights
- **Unified Sovereign Live Runtime (`src/core/solo_runtime.py`)**: Coordinates L1 Tendermint WebSocket feeds, Arbitrum gTrade / Ostium pollers, Solana Meme Cabal snipers, and Mechanical Oracle probes.
- **Trapped-Whale FADE Inversion**: Automatically triggers counter-trade signals when on-chain whale `safety_buffer <= 0.02` (2.0%).
- **MaironCode Live Cockpit Bot (`src/telegram/cockpit_bot.py`)**: Anti-spam live terminal maintaining ONE master pinned status card edited every 3 seconds.
- **$100 Virtual Margin Ledger (`src/ledger/vault.py`)**: WAL-backed atomic margin allocation and mark-to-market settlement.
- **Adaptive Reinforcement Learning (`src/brain/contextual_bandit.py`)**: LinUCB contextual bandit scaling whale trust weights dynamically.
- **Anti-Rug Guard (`src/meme/anti_rug.py`)**: Verifies LP burn, mint revocation, freeze revocation, and honeypot taxes.

---

## Quick Start
```bash
# 1. Test Operational Readiness
python scripts/healthcheck.py

# 2. Launch Cockpit Runtime
python scripts/run_solo_cockpit.py

# 3. Run Phase 5 Tests
python tests/test_phase5_cockpit.py
```
