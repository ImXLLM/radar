# 🏛️ KAIROS-SOLO // EXECUTIVE ALPHA INVENTORY & REPO DOSSIER
**Document ID:** `KAIROS-INV-2026-STAGE1`  
**Classification:** SOVEREIGN INSTITUTIONAL AUDIT (STAGE 1: DISCOVERY & ASSET CATALOG)  
**Auditor:** Chief Quant Auditor // Arena Agent Mode  
**Commander / Author:** `ImXLLM`  
**Target Repository:** `https://github.com/ImXLLM/radar.git`  
**Date:** 2026-12-30 (UTC)  

---

## 1. EXECUTIVE SUMMARY FOR COMMANDER REVIEW

This dossier delivers **Stage 1: Discovery, Audit & Asset Inventory** of the sovereign codebase footprint authored by Commander **ImXLLM**. Under strict two-stage protocol, **no core trading runtime or synthesis strategies in `radar` have been altered**. The objective was to perform source-level AST reconnaissance and algorithmic pattern cataloging across all author-crafted repositories, extracting institutional-grade primitives that can directly upgrade KAIROS-SOLO's multi-regime intelligence, execution reliability, and Telegram cockpit surface in Stage 2.

### 1.1 The Sovereign Lineage
Across the Commander's portfolio, a coherent, highly disciplined engineering doctrine emerges:
1. **The Pure-Integer / Zero-Float Doctrine:** Money, slippage, prices, and volumes are mathematically barred from standard IEEE-754 floating-point operations. In `ImXLLM/OneRing` and transplanted into `ImXLLM/0x` and `ImXLLM/MaironCode`, all financial calculations execute on an exact `Precise` $i128$ engine and $10^{-6}$ fixed-point micro-unit wire math ($i64$).
2. **Fail-Closed Zero-HITL Autonomy:** Systems are built to operate with zero human-in-the-loop dependencies, sealed by compile-time safety (`#![forbid(unsafe_code)]` in Rust; strict transactional WAL and Alembic migrations in Python). Reorgs, RPC timeouts, and corrupt inputs fail-closed rather than guessing state.
3. **Double-Spend Immutability & Floating-Cent Jitter:** A proprietary floating-cent jitter protocol (+$\Delta$ cents) maps on-chain EVM Transfer logs deterministically to internal state machines, combined with SQL primary key consumption guards `consumed_txs(tx_hash, log_index)`.
4. **Zero-DevOps Cloud-Native Topology:** All production services are containerized for Railway PaaS or single-process worker/daemon architectures with volume mounts, memory caps ($\le 200\text{ MB}$), and automated nightly dispatchers.

---

## 2. MASTER REPOSITORY MATRIX

| # | Repository | Visibility | Primary Lang | Architecture / Stack | Commits / Activity | Summary of Contents |
|---|---|---|---|---|---|---|
| **1** | **`ImXLLM/radar`** | Public (Sovereign) | Python 3.11 | Asyncio, WebSockets, Aiogram v3, SQLite3 WAL | 7 Commits (v1.0.0-RC1) | **KAIROS-SOLO:** Smart Money & Trader Radar. Trapped-whale FADE rectification, L1 WS feeds, Arbitrum multi-RPC circuit breaker, Telegram Cockpit. |
| **2** | **`ImXLLM/0x`** | Public | Rust 2021 | 4-Crate Cargo Workspace, Axum 0.8, Sqlx SQLite WAL, tiny-keccak | 24 Commits (Step 1–3 Sealed) | **0x Steel Core:** Autonomous Zero-HITL digital goods store. Pure-Rust Base Mainnet USDT Transfer log scanner (no ethers/alloy), floating-cent jitter, AWS SigV4 R2 presigner. |
| **3** | **`ImXLLM/MaironCode`** | Public | Python 3.11 | Aiogram v3, SQLAlchemy Async, Alembic, OpenAI-compatible AI | 9+ Commits (Production Railway) | **MaironCode:** Sovereign e-commerce & Telegram cockpit bot with multi-RPC failover, Fernet-encrypted hourly backups, transactional marketing broadcast queue. |
| **4** | **`ImXLLM/OneRing`** | Public (Foundational) | Rust 2024 / TS | 11-Crate Monorepo (`kian-db`, `kian-wallet`, `kian-ai`, `hermes`), Next.js 16 | 41 Commits (v1.0.2) | **OneRing / KIAN v2 / MAIRON:** Sovereign AI-agent kernel, double-entry micro-ledger, zero-card inference mesh, CAS-locked escrow, REA 92/100 audit doctrine. |
| **5** | **`ImXLLM/mairon`** | Public | JavaScript / Node | Three.js, ES Modules, Custom Game Engine, Playwright | 6 Commits (v0.0.3) | **Mairon Game Kernel:** Immersive strategy simulation engine, block-by-block lifecycle architecture, headless economy simulation, auto-quality 60 FPS manager. |
| **6** | **`ImXLLM/dezhban-arda`** | Public | JS / C++ / Web | Three.js, Electron, NSIS, Procedural World | Releases v1.4.0 (ARDA Step 4) | **Dezhban / ARDA:** 80km seamless procedural open world, 5-level LOD render pipeline, headless 27-army simulation, float32 precision budget $< 5\text{ mm}$. |

---

## 3. PROPRIETARY ALPHA ASSET CATALOG

This catalog classifies the Commander's algorithmic assets into the 5 mandated institutional domains:

### Category 1: Execution & Routing Alpha

#### Asset 1.1: Native EVM Event Log Decoder & Floating-Cent Jitter Matcher
- **Source Repository & Path:** `ImXLLM/0x` $\rightarrow$ `crates/store_money/src/micro.rs` & `crates/store_server/src/rpc.rs` (Transplanted from `OneRing` @ `51a8e8fe`)
- **Core Mechanism / Pattern Name:** `NativeErc20TransferDecoder` + `FloatingCentJitter`
- **Architectural Summary:** Eliminates heavy Web3 abstraction crates (`ethers`, `alloy`, `web3.py`). Directly decodes EVM `topic0` Keccak hash (`0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef`) and 32-byte padded addresses natively in memory. Generates order-unique deterministic floating-cent offsets ($+\$0.01 \dots +\$0.25$) to isolate and identify deposit flows without requiring individual HD deposit addresses.
- **Alpha Novelty Score:** **9.5 / 10**
- **Strategic Utility for KAIROS-SOLO:** Can decode on-chain DEX swaps and liquidity pool injections on Arbitrum and Base at bare-metal speed with zero serialization overhead and zero external Web3 dependencies.

#### Asset 1.2: Atomic Anti-Double-Spend Mutation & Consumed-TX Guard
- **Source Repository & Path:** `ImXLLM/0x` $\rightarrow$ `crates/store_db/migrations/0004_autonomous_engine.sql`
- **Core Mechanism / Pattern Name:** `ConsumedTxAtomicFence`
- **Architectural Summary:** Uses SQL `PRIMARY KEY (tx_hash, log_index)` with `BEGIN IMMEDIATE` transaction serialization in SQLite WAL mode. When a transfer log matches an expected order or signal, the state transition is coupled atomically with inserting into `consumed_txs`. Any replay attempt or re-mined log instantly collides and aborts fail-closed.
- **Alpha Novelty Score:** **9.0 / 10**
- **Strategic Utility for KAIROS-SOLO:** Perfect invariant for trade execution in `src/ledger/vault.py`. Prevents duplicate signal execution when WebSockets reconnect or poller cursors rewind across block reorganizations.

---

### Category 2: Risk & Capital Preservation

#### Asset 2.1: Spec-9B Fixed-Point Tolerance Gate
- **Source Repository & Path:** `ImXLLM/0x` $\rightarrow$ `crates/store_money/src/micro.rs`
- **Core Mechanism / Pattern Name:** `Spec9bToleranceGate`
- **Architectural Summary:** Pure fixed-point tolerance checking on wire values: `paid >= expected - 50_000` (5 cents in micro-USDT). Accumulates partial micro-credits monotonically while treating overpayment as unallocated tip. Structurally prevents fractional decimal rounding attacks or float drift.
- **Alpha Novelty Score:** **8.5 / 10**
- **Strategic Utility for KAIROS-SOLO:** Serves as a slippage and fee gate for arbitrage routing and order fills. Enforces strict zero-loss boundary conditions on synthetic fills and margin liquidations.

#### Asset 2.2: CCXT Core `Precise` $i128$ Mathematical Engine
- **Source Repository & Path:** `ImXLLM/0x` $\rightarrow$ `crates/store_money/src/ccxt_core.rs` (from `OneRing/crates/wallet/src/ccxt_core.rs`)
- **Core Mechanism / Pattern Name:** `PreciseDecimalMath`
- **Architectural Summary:** A complete, zero-dependency integer arithmetic engine implementing arbitrary-precision string/integer decimal manipulation without floating-point representation. Supports exact Banker's rounding, truncation, scientific notation expansion, and micro-unit scaling.
- **Alpha Novelty Score:** **9.0 / 10**
- **Strategic Utility for KAIROS-SOLO:** Replaces Python's binary `float` in position sizing, PnL accounting, and contextual bandit reward normalization, guaranteeing exact ledger reconciliation to the $0.000001$ USDT mark.

---

### Category 3: Async Queuing & Anti-Flood Patterns

#### Asset 3.1: Transactional Rate-Limited Marketing Outbox & Adaptive Backoff
- **Source Repository & Path:** `ImXLLM/MaironCode` $\rightarrow$ `broadcasting.py`
- **Core Mechanism / Pattern Name:** `AdaptiveTokenOutbox`
- **Architectural Summary:** Multi-tenant async queue dispatcher maintaining an outbox table of deliveries. Calculates rate budgets per second (capped at 15–30 msgs/s), checks opt-out state atomically, catches Telegram 429 `Retry-After` exceptions, and dynamically throttles delivery using `await asyncio.sleep(retry_after)`. Automatically marks users who blocked the bot as permanently inactive without throwing unhandled exceptions.
- **Alpha Novelty Score:** **8.8 / 10**
- **Strategic Utility for KAIROS-SOLO:** Upgrades `src/telegram/cockpit_bot.py`. Ensures high-frequency trade alerts, liquidation warnings, and PnL updates never encounter Telegram API bans or flood limits during high-volatility market crashes.

#### Asset 3.2: Single-Message In-Place Dashboard Engine
- **Source Repository & Path:** `ImXLLM/MaironCode` $\rightarrow$ `handlers/menu.py` & `ImXLLM/radar` $\rightarrow$ `src/telegram/cockpit_bot.py`
- **Core Mechanism / Pattern Name:** `InPlaceTelegramCanvas`
- **Architectural Summary:** Operates a single pinned master status message edited in-place via `bot.edit_message_text`. Compares message SHA-256 / text equality prior to dispatching network requests to eliminate redundant HTTP payload transfers and avoid chat spam.
- **Alpha Novelty Score:** **8.2 / 10**
- **Strategic Utility for KAIROS-SOLO:** Already adopted in Phase 5 for the Commander Cockpit; can be enhanced with MaironCode's callback routing for zero-latency parameter tuning.

---

### Category 4: Data Feeds & Telemetry

#### Asset 4.1: Multi-RPC Rotating Circuit Breaker with Exponential Jitter Backoff
- **Source Repository & Path:** `ImXLLM/MaironCode` $\rightarrow$ `payments/rpc.py` & `ImXLLM/0x` $\rightarrow$ `crates/store_server/src/rpc.rs`
- **Core Mechanism / Pattern Name:** `MultiEndpointJitterBreaker`
- **Architectural Summary:** Dual and triple-endpoint JSON-RPC failover manager. Probes primary node, intercepts HTTP 429, transport timeouts, or JSON-RPC rate-limit codes, applies a random jittered exponential backoff ($2\text{s} \rightarrow 4\text{s} \rightarrow 8\text{s} \rightarrow 16\text{s} \rightarrow 30\text{s}$), and seamlessly swings traffic to fallback pools (`PublicNode`, `dRPC`, `Ankr`). Distinguishes between transient errors (retry) and permanent errors (abort immediately).
- **Alpha Novelty Score:** **9.2 / 10**
- **Strategic Utility for KAIROS-SOLO:** Strengthens `src/core/resilience.py`. Gives KAIROS-SOLO uninterrupted block-scanning and oracle querying capability across public zero-cost RPC tiers.

#### Asset 4.2: Scanner Cursor & Tip Heartbeat Monitor
- **Source Repository & Path:** `ImXLLM/0x` $\rightarrow$ `crates/store_server/src/bin/worker.rs` & `ImXLLM/MaironCode` $\rightarrow$ `monitoring.py`
- **Core Mechanism / Pattern Name:** `TipHeartbeatSentry`
- **Architectural Summary:** Background loop executing sliding-window log sweeps (e.g., 50 blocks). Tracks `last_scanned_block` in persistent storage alongside a `last_beat` epoch timestamp. A watchdog alerts the commander if the tip becomes stale ($> 120\text{ s}$ lag) or if re-org depth exceeds safe confirmation parameters.
- **Alpha Novelty Score:** **8.7 / 10**
- **Strategic Utility for KAIROS-SOLO:** Ideal for monitoring Arbitrum gTrade / Ostium poller health (`src/ingestion/gains_feed.py`), raising instant Telegram alerts if off-chain indexing drops behind chain tip.

---

### Category 5: Heuristic & Predictive Logic

#### Asset 5.1: Mairon REA Bayesian Scoring Engine & Dynamic Quality Ladder
- **Source Repository & Path:** `ImXLLM/OneRing` $\rightarrow$ `docs/vault` & `ImXLLM/mairon` $\rightarrow$ `src/main.js` (`autoQuality`)
- **Core Mechanism / Pattern Name:** `BayesianReaGovernor` + `DynamicQualityLadder`
- **Architectural Summary:** In `OneRing`, a Sybil-resistant Bayesian 5-star evaluation framework weighs incoming signals against historical confidence priors. In `mairon`, an adaptive feedback loop continuously monitors frame execution latency and automatically steps down simulation detail when execution budget thresholds are breached to guarantee sustained 60 FPS performance.
- **Alpha Novelty Score:** **8.9 / 10**
- **Strategic Utility for KAIROS-SOLO:** Can be mapped directly into KAIROS-SOLO's LinUCB Contextual Bandit (`src/brain/contextual_bandit.py`). When container RAM approaches the 200MB threshold or RPC latency exceeds 1500ms, the engine dynamically steps down ingestion depth and historical rolling horizons to protect container liveness.

#### Asset 5.2: Multi-Regime Headless World & Combat Simulators
- **Source Repository & Path:** `ImXLLM/dezhban-arda` & `ImXLLM/mairon` $\rightarrow$ `tools/combat.mjs`
- **Core Mechanism / Pattern Name:** `HeadlessCrucibleRunner`
- **Architectural Summary:** Fully decoupled simulation kernels running multi-day headless economic and tactical loops across thousands of agents without rendering dependencies.
- **Alpha Novelty Score:** **8.5 / 10**
- **Strategic Utility for KAIROS-SOLO:** Directly aligns with `src/crucible/crucible_engine.py` (Phase 4 365-day historical backtest), providing inspiration for headless Monte Carlo parameter sweeps.

---

## 4. COMPARATIVE UTILITY MATRIX: ASSETS $\rightarrow$ KAIROS-SOLO UPGRADES

| Proprietary Asset | Source Repo | Target Module in `radar` | Concrete Upgrade in Stage 2 |
|---|---|---|---|
| **`PreciseDecimalMath`** | `0x` / `OneRing` | `src/ledger/vault.py` | Eliminate binary float rounding in $100 virtual margin ledger; lock micro-USDT precision ($i128$). |
| **`MultiEndpointJitterBreaker`** | `MaironCode` / `0x` | `src/core/resilience.py` | Add exponential backoff with random jitter to RPC failover pool; track RPC health metrics per endpoint. |
| **`ConsumedTxAtomicFence`** | `0x` | `src/ledger/vault.py` | Protect FADE and Oracle trade execution with unique atomic hash keys to prevent double-execution. |
| **`AdaptiveTokenOutbox`** | `MaironCode` | `src/telegram/cockpit_bot.py` | Add Telegram token-bucket flood prevention and graceful handling for network disconnects/429s. |
| **`DynamicQualityLadder`** | `mairon` | `src/core/solo_runtime.py` | Dynamic throttling: if memory or RPC latency spikes, auto-throttle poller frequencies to preserve RAM $\le 200\text{ MB}$. |
| **`NativeErc20TransferDecoder`** | `0x` | `src/ingestion/gains_feed.py` | Zero-dependency native parsing of raw log topics on Arbitrum, bypassing third-party library overhead. |

---

## 5. RECOMMENDATIONS FOR STAGE 2 (KEEP VS. DISCARD)

### 5.1 What to Discard (Noise / Irrelevant Vectors):
1. **Game Rendering & Spatial Assets:** Three.js meshes, shaders, terrain heightmaps, and audio modules from `mairon` and `dezhban-arda` have no bearing on quantitative trading.
2. **E-Commerce Web Surfaces:** HTML/CSS/JS frontend assets, shopping cart models, coupon engines, and guest checkout sessions from `MaironCode` and `0x/apps/web` should be left out of the trading engine.
3. **Heavy Web3 Frameworks:** Reject any external web3/ethers/alloy/solana-py bloat that inflates container size beyond Railway's 200MB threshold.

### 5.2 What to Keep & Transplant in Stage 2:
1. **Integer Precision Kernel:** Port the Commander's `Precise` integer math and micro-USDT wire handling into Python (`src/ledger/precise_math.py`).
2. **Deterministic Anti-Replay Guard:** Implement `consumed_signals` SQLite WAL fencing in the ledger.
3. **MaironCode Resilience & Backoff:** Upgrade the RPC and Telegram dispatch loops with proven exponential jitter backoff and token-bucket rate limits.
4. **Adaptive Resource Ladder:** Implement the `DynamicQualityLadder` pattern to keep container RAM strictly under the 200MB Railway SLA.

---

## 6. VERIFICATION & SECURITY ATTESTATION

- **Secret Invariant Check:** Passed. Zero private keys, seed phrases, bot tokens, or API credentials appear in this audit dossier or repository history.
- **Repository Integrity:** No production runtime code in `radar` has been modified during this Stage 1 discovery audit.
- **Next Phase:** Awaiting Commander confirmation to proceed to **Stage 2: Algorithmic Synthesis & Codebase Hardening**.
