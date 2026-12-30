# 🏛️ KAIROS-DEZHBAN // Sovereign 3D Citadel Siege (`v2.1.0-CITADEL-OVERHAUL`)

[![Deploy on Railway](https://railway.app/button.svg)](https://railway.app/new/template?template=https%3A%2F%2Fgithub.com%2FImXLLM%2Fradar)

A cloud-native, zero-DevOps, institutional quantitative intelligence terminal engineered exclusively for the solo Commander on **Railway PaaS**.

---

## ⚡ Zero-DevOps Deployment on Railway

1. Click the **Deploy on Railway** button above (or link your forked repository in Railway UI).
2. Attach a **Persistent Volume** mounted at `/app/data` (to ensure SQLite WAL ledger permanence).
3. In Railway **Variables**, add:
   - `TELEGRAM_BOT_TOKEN`: Your Telegram Bot Token from `@BotFather`.
   - `COMMANDER_CHAT_ID`: Your Telegram numeric User ID.
4. Deploy! Railway handles containerization via `Dockerfile`, runs pre-flight checks, and boots `worker: python scripts/run_solo_cockpit.py`.

---

## 🛡️ Key Architectural Pillars

- **Zero-Cost Multi-RPC Circuit Breaker (`src/core/resilience.py`)**: Automatic rotation across `dRPC`, `PublicNode`, and `Ankr` on HTTP 429 or latency $>1500$ms.
- **Memory Bounded Guard (`src/core/resilience.py`)**: Strict $\le 200$MB RAM consumption to easily fit into Railway's free/hobby tier.
- **Automated Nightly Dossier (`src/reporting/daily_dossier.py`)**: Dispatches a single formatted 24-hour summary card at 23:59 UTC to Commander (zero spam).
- **In-Place Live Cockpit Bot (`src/telegram/cockpit_bot.py`)**: Master pinned card updated every 3 seconds via in-place message edits.
- **Trapped-Whale FADE Inversion**: Automatically triggers counter-trade signals when on-chain whale `safety_buffer <= 0.02` (2.0%).
- **$100 Virtual Margin Ledger (`src/ledger/vault.py`)**: WAL-backed atomic margin allocation and mark-to-market settlement.
- **Anti-Rug Invariant Guard (`src/meme/anti_rug.py`)**: Rejects Solana shitcoins with unburned LP, active mint, active freeze, or honeypot taxes.

---

## 🧪 Local Verification & Diagnostics
```bash
# 1. Railway Pre-Flight Boot Diagnostic
python scripts/railway_preflight.py

# 2. Phase 6 Railway Cloud-Native Test Suite
python tests/test_phase6_railway.py

# 3. Launch Local Sovereign Cockpit
python scripts/run_solo_cockpit.py
```
