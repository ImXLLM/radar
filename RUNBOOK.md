# 🛰️ COMMANDER OPERATIONAL RUNBOOK
**SYSTEM:** Zero-Touch Smart Money & Trader Radar  
**ARCHITECTURE:** 10-Asset Matrix // L1 Tendermint + Arbitrum EVM // Radical Brutalist TMA  
**OPERATIONAL GOAL:** Autonomous Solo Deployment with Zero Manual Intervention

---

## 1. High-Level Architecture Overview

```text
┌─────────────────────────┐       ┌──────────────────────────┐
│  HYPERLIQUID L1 WS      │       │   ARBITRUM ONE RPC POOL  │
│  Tendermint Perp Stream │       │   dRPC / Public / Ankr   │
│  (BTC, ETH, BNB, SOL)   │       │   (Gold, US100, G10 FX)  │
└────────────┬────────────┘       └────────────┬─────────────┘
             │                                 │
             └────────────────┬────────────────┘
                              ▼
                ┌───────────────────────────┐
                │     CENTRAL EVENTBUS      │
                │  Normalized Whale Signals │
                └─────────────┬─────────────┘
                              │
       ┌──────────────────────┼──────────────────────┐
       ▼                      ▼                      ▼
┌──────────────┐      ┌──────────────┐      ┌──────────────────┐
│ CONVERGENCE  │      │ TRAP RADAR   │      │ SIGNAL OUTBOX    │
│ ENGINE (15m) │      │ LIQUIDATION  │      │ 15 msg/s + 429   │
│ Consensus    │      │ Squeeze (≤3%)│      │ RetryAfter Guard │
└──────┬───────┘      └──────┬───────┘      └────────┬─────────┘
       │                     │                       │
       └─────────────────────┼───────────────────────┘
                             ▼
              ┌─────────────────────────────┐
              │    FASTAPI & WEBSOCKET      │
              │  HMAC-SHA256 Cryptographic  │
              │  TMA Auth + SQLite WAL Hub  │
              └──────────────┬──────────────┘
                             ▼
              ┌─────────────────────────────┐
              │    TELEGRAM MINI APP        │
              │  Brutalist 4-Screen Terminal│
              └─────────────────────────────┘
```

---

## 2. First-Time Production Deployment

### Step 1: Configure Environment Variables
Copy the configuration template:
```bash
cp .env.example .env
```

Edit `.env` with your operational credentials:
```ini
TELEGRAM_BOT_TOKEN="123456789:ABCDefghIJKLmnOPQRstuvWXYZ_1234567"
TELEGRAM_CHAT_ID="-1001234567890"
COMMANDER_CHAT_ID="987654321"
MINI_APP_URL="https://t.me/MyRadarBot/app"
TREASURY_ADDRESS="0x38642007bbfbdb4f151baabfc9cf333085413687"
VIP_PRICE_USDT="35.00"
PORT="8000"
ENV="production"
```

### Step 2: Run Pre-Flight Diagnostics
Verify all RPC endpoints, Hyperliquid WebSocket connections, and SQLite storage permissions before launch:
```bash
make preflight
```

### Step 3: Launch Production Docker Cluster
```bash
make up
```

Check live container logs:
```bash
make logs
```

---

## 3. Telegram Mini App (TMA) Configuration

1. Open Telegram and message **`@BotFather`**.
2. Send `/mybots` and select your Radar bot.
3. Select **Bot Settings** → **Menu Button** → **Configure menu button**.
4. Enter your public domain URL where the FastAPI app is hosted (e.g., `https://radar.yourdomain.com`).
5. Set the Menu Button title to: `⚡ RADAR TERMINAL`.
6. Users launching the app will now be cryptographically authenticated via `X-Telegram-Init-Data` HMAC-SHA256 signatures.

---

## 4. On-Chain Settlement & Anti-Replay Mechanism

### Exact-Amount Micro-Jitter Settlement
1. Invoices are issued for `$35.00` with a pseudorandom micro-deduction ($0.001 - $0.050 USDT).
2. The user is instructed to send the **exact** amount (e.g., `34.982145 USDT`).
3. Settlement verifies:
   - Emitting contract is strictly Arbitrum Tether: `0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9`.
   - Recipient matches `TREASURY_ADDRESS`.
   - Transaction status is strictly `1` (Success).
   - Value transferred meets or exceeds the required 6-decimal integer.
4. **Anti-Replay Rule:** `tx_hash` is marked `UNIQUE` in the database; double-spend redemptions are rejected instantly.

---

## 5. Emergency Overrides & Operational Controls

### A. Telegram Remote Commands (Commander Chat Only)
Gated strictly to `COMMANDER_CHAT_ID`:
* `/grant_vip <user_id> <days>`: Instant manual VIP activation.
* `/revoke_vip <user_id>`: Instant VIP clearance revocation.
* `/stats`: Live database telemetry on registered users, VIPs, and collected USDT.

### B. Commander Host CLI (`radar_ctl.py`)
Run operational commands directly from the server:
```bash
# Query live surveillance status & metrics
python radar_ctl.py status

# Grant 30 days VIP clearance
python radar_ctl.py grant 777888999 30

# Revoke VIP clearance
python radar_ctl.py revoke 777888999
```

### C. Makefile Shortcuts
```bash
make status      # View telemetry cockpit
make test        # Run 5,000-trade Chaos Simulator
make down        # Stop container cluster
```
