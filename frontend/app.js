// Brutalist Single-Scroll Terminal Client
let tg = null;
let currentUserId = 999999999;
let activeAssetFilter = 'ALL';
let isUserVip = false;
let currentInvoiceId = null;

// Initialize Telegram WebApp SDK if present
if (window.Telegram && window.Telegram.WebApp) {
  tg = window.Telegram.WebApp;
  tg.ready();
  tg.expand();
  if (tg.initDataUnsafe && tg.initDataUnsafe.user) {
    currentUserId = tg.initDataUnsafe.user.id;
  }
}

// Fallback or URL param override for user_id
const urlParams = new URLSearchParams(window.location.search);
if (urlParams.get('user_id')) {
  currentUserId = parseInt(urlParams.get('user_id'));
}

document.addEventListener('DOMContentLoaded', () => {
  setupAssetSelector();
  setupVipModal();
  setupAiWidget();
  fetchInitialCockpitState();
  connectWebSocket();
});

// ------------------------------------------------------------------
// 1. ASSET SELECTOR BAR (10 ASSETS)
// ------------------------------------------------------------------
function setupAssetSelector() {
  const buttons = document.querySelectorAll('.asset-btn');
  buttons.forEach(btn => {
    btn.addEventListener('click', () => {
      buttons.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      activeAssetFilter = btn.dataset.asset;
      fetchInitialCockpitState();
    });
  });
}

// ------------------------------------------------------------------
// 2. FETCH COCKPIT STATE (SCREENS 1, 2, 3, 4)
// ------------------------------------------------------------------
async function fetchInitialCockpitState() {
  try {
    const res = await fetch(`/api/v1/radar/cards?user_id=${currentUserId}&asset=${activeAssetFilter}`);
    if (!res.ok) return;
    const data = await res.json();
    isUserVip = data.is_vip || false;

    updateVipStatusUI(isUserVip);
    renderScreen1Feed(data.live_feed || []);
    renderScreen2Convergence(data.convergence || {});
    renderScreen3Traps(data.trap_radar?.traps || []);
    renderScreen4Bias(data.market_bias || {});
  } catch (err) {
    console.error('Failed to load cockpit state:', err);
  }
}

function updateVipStatusUI(vip) {
  const badge = document.getElementById('vip-status-badge');
  const floatBar = document.getElementById('floating-vip-bar');
  if (vip) {
    badge.className = 'badge-vip';
    badge.textContent = 'TIER: VIP LIFETIME';
    if (floatBar) floatBar.style.display = 'none';
  } else {
    badge.className = 'badge-free';
    badge.textContent = 'TIER: FREE PREVIEW';
    if (floatBar) floatBar.style.display = 'flex';
  }
}

// ------------------------------------------------------------------
// 3. RENDER SCREEN 1: LIVE FEED
// ------------------------------------------------------------------
function renderScreen1Feed(feedItems) {
  const container = document.getElementById('feed-container');
  if (!container) return;

  if (feedItems.length === 0) {
    container.innerHTML = `<div class="brutalist-card"><span class="cell-label">Scanning 10 domains for whale flow...</span></div>`;
    return;
  }

  container.innerHTML = feedItems.map(item => `
    <div class="brutalist-card">
      <div class="card-top">
        <span class="card-asset">[${item.asset}]</span>
        <span class="${item.side === 'LONG' ? 'card-side-long' : 'card-side-short'}">${item.side} ${item.leverage || '1x'}</span>
      </div>
      <div class="card-grid">
        <div class="grid-cell"><span class="cell-label">ENTRY</span><span class="cell-val">${item.entry}</span></div>
        <div class="grid-cell"><span class="cell-label">SIZE</span><span class="cell-val">${item.size}</span></div>
        <div class="grid-cell"><span class="cell-label">COLLATERAL</span><span class="cell-val">${item.metric_val || 'CROSS'}</span></div>
        <div class="grid-cell"><span class="cell-label">SOURCE</span><span class="cell-val">Tendermint / Arb</span></div>
      </div>
      <div class="card-footer">
        <span>WHALE: ${item.whale}</span>
        <span>ID: ${item.id}</span>
      </div>
    </div>
  `).join('');
}

// ------------------------------------------------------------------
// 4. RENDER SCREEN 2: CONVERGENCE CONSENSUS
// ------------------------------------------------------------------
function renderScreen2Convergence(conv) {
  if (!conv) return;
  const assetEl = document.getElementById('conv-asset');
  const statusEl = document.getElementById('conv-status');
  const deployedEl = document.getElementById('conv-deployed');
  const entryEl = document.getElementById('conv-entry');
  const hitrateEl = document.getElementById('conv-hitrate');
  const tbody = document.getElementById('conv-table-body');

  if (assetEl) assetEl.textContent = conv.asset || 'MONITORING 10 DOMAINS';
  if (statusEl) statusEl.textContent = conv.status || '[!] SCANNING NETWORK // 10 ASSETS ACTIVE';
  if (deployedEl) deployedEl.textContent = conv.total_deployed || '$0 USD';
  if (entryEl) entryEl.textContent = conv.avg_entry || '$0.00';
  if (hitrateEl) hitrateEl.textContent = conv.hit_rate || '84.2%';

  if (tbody && conv.table && conv.table.length > 0) {
    tbody.innerHTML = conv.table.map(row => `
      <tr>
        <td>${row.wallet}</td>
        <td>${row.size}</td>
        <td>${row.leverage}</td>
        <td>${row.time}</td>
      </tr>
    `).join('');
  }
}

// ------------------------------------------------------------------
// 5. RENDER SCREEN 3: TRAP RADAR (LIQUIDATION SQUEEZE)
// ------------------------------------------------------------------
function renderScreen3Traps(traps) {
  const container = document.getElementById('traps-container');
  if (!container) return;

  if (!traps || traps.length === 0) {
    container.innerHTML = `<div class="trap-card"><span class="cell-label">No near-liquidation cascades detected for ${activeAssetFilter}.</span></div>`;
    return;
  }

  container.innerHTML = traps.map(t => {
    const isCritical = t.urgency === 'CRITICAL' || t.buffer_pct <= 3.0;
    const barBlocks = Math.max(1, Math.min(16, Math.round((t.buffer_pct / 6.0) * 16)));
    const filledBar = '█'.repeat(barBlocks);
    const emptyBar = '░'.repeat(Math.max(0, 16 - barBlocks));
    const monoGauge = `[${filledBar}${emptyBar}]`;

    const markFormatted = t.mark_price < 10 ? `$${t.mark_price.toFixed(4)}` : `$${t.mark_price.toLocaleString()}`;
    const liqFormatted = t.liquidation_price < 10 ? `$${t.liquidation_price.toFixed(4)}` : `$${t.liquidation_price.toLocaleString()}`;
    const notionalFormatted = `$${(t.notional_usd / 1e6).toFixed(2)}M`;

    return `
      <div class="trap-card ${isCritical ? 'critical' : ''}">
        <div class="trap-header">
          <span>[${t.asset}] ${t.trap_type === 'SHORT_SQUEEZE' ? 'SHORT SQUEEZE RISK' : 'LONG CASCADE FLUSH'}</span>
          <span class="trap-danger-badge ${isCritical ? 'critical' : 'high'}">${t.urgency}</span>
        </div>
        <div class="trap-telemetry">
          <span>TARGET: ${t.whale_handle}</span>
          <span>MARK: ${markFormatted}</span>
          <span>LIQ: ${liqFormatted}</span>
          <span>VAL: ${notionalFormatted} (${t.leverage.toFixed(0)}x)</span>
        </div>
        <div class="trap-gauge-box">
          <span class="gauge-mono-bar ${isCritical ? 'critical' : 'high'}">BUFFER: ${monoGauge}</span>
          <span class="gauge-buffer-text">${t.buffer_pct.toFixed(2)}% [${t.urgency}]</span>
        </div>
      </div>
    `;
  }).join('');
}

// ------------------------------------------------------------------
// 6. RENDER SCREEN 4: MARKET BIAS & NET CAPITAL COCKPIT
// ------------------------------------------------------------------
function renderScreen4Bias(bias) {
  if (!bias) return;
  const longBar = document.getElementById('bias-long-bar');
  const shortBar = document.getElementById('bias-short-bar');
  const longText = document.getElementById('bias-long-text');
  const shortText = document.getElementById('bias-short-text');
  const activeAsset = document.getElementById('bias-active-asset');
  const postureVal = document.getElementById('bias-posture-val');
  const notionalVal = document.getElementById('bias-notional-val');
  const convCount = document.getElementById('bias-conv-count');
  const badge = document.getElementById('bias-symbol-badge');

  const longPct = bias.long_pct || 50;
  const shortPct = bias.short_pct || 50;

  if (longBar) longBar.style.width = `${longPct}%`;
  if (shortBar) shortBar.style.width = `${shortPct}%`;
  if (longText) longText.textContent = `LONG: ${longPct}% (${bias.long_val || ''})`;
  if (shortText) shortText.textContent = `SHORT: ${shortPct}% (${bias.short_val || ''})`;

  if (activeAsset) activeAsset.textContent = activeAssetFilter === 'ALL' ? 'ALL 10 ASSETS' : activeAssetFilter;
  if (postureVal) postureVal.textContent = bias.posture || 'BALANCED SKEW';
  if (notionalVal) notionalVal.textContent = bias.net_notional || '$100M';
  if (convCount) convCount.textContent = `${bias.convergence_count_24h || 0} CONSENSUS TRIGGERS`;
  if (badge) badge.textContent = activeAssetFilter;
}

// ------------------------------------------------------------------
// 7. REAL-TIME WEBSOCKET LISTENER
// ------------------------------------------------------------------
function connectWebSocket() {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${protocol}//${window.location.host}/ws/stream?user_id=${currentUserId}`;
  const ws = new WebSocket(wsUrl);

  ws.onopen = () => {
    document.getElementById('network-status').textContent = 'RPC: ARB-ONE [STREAMING]';
  };

  ws.onmessage = (e) => {
    try {
      const msg = JSON.parse(e.data);
      if (msg.type === 'SNAPSHOT') {
        const d = msg.data;
        isUserVip = d.is_vip || false;
        updateVipStatusUI(isUserVip);
        renderScreen1Feed(d.live_feed || []);
        renderScreen2Convergence(d.convergence || {});
        renderScreen3Traps(d.trap_radar?.traps || []);
        renderScreen4Bias(d.market_bias || {});
      } else if (msg.type === 'TRADE_EXECUTION') {
        fetchInitialCockpitState();
      } else if (msg.type === 'CONVERGENCE_ALERT') {
        renderScreen2Convergence(msg.data);
      } else if (msg.type === 'TRAP_ALERT') {
        fetchInitialCockpitState();
      }
    } catch (err) {
      console.error('WebSocket parse error:', err);
    }
  };

  ws.onclose = () => {
    document.getElementById('network-status').textContent = 'RPC: RECONNECTING...';
    setTimeout(connectWebSocket, 3000);
  };
}

// ------------------------------------------------------------------
// 8. TACTICAL AI COPILOT WIDGET
// ------------------------------------------------------------------
function setupAiWidget() {
  const submitBtn = document.getElementById('ai-submit-btn');
  const queryInput = document.getElementById('ai-user-query');
  const responseBox = document.getElementById('ai-response-box');
  const responseText = document.getElementById('ai-response-text');
  const modeBadge = document.getElementById('ai-mode-badge');
  const quickBtns = document.querySelectorAll('.ai-quick-btn');

  quickBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      queryInput.value = btn.dataset.query;
      executeAiQuery();
    });
  });

  if (submitBtn) {
    submitBtn.addEventListener('click', executeAiQuery);
  }

  if (queryInput) {
    queryInput.addEventListener('keypress', (e) => {
      if (e.key === 'Enter') executeAiQuery();
    });
  }

  async function executeAiQuery() {
    const q = queryInput.value.trim();
    if (!q) return;

    submitBtn.disabled = true;
    submitBtn.textContent = 'ANALYZING...';
    responseBox.classList.remove('hidden');
    responseText.textContent = 'Gathering live EventBus & Liquidation telemetry...';

    try {
      const headers = { 'Content-Type': 'application/json' };
      if (window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.initData) {
        headers['X-Telegram-Init-Data'] = window.Telegram.WebApp.initData;
      }

      const res = await fetch('/api/v1/radar/ai/query', {
        method: 'POST',
        headers: headers,
        body: JSON.stringify({ query: q, asset: activeAssetFilter }),
      });

      const data = await res.json();
      responseText.textContent = data.reply || 'No tactical readout returned.';
      if (modeBadge) modeBadge.textContent = data.mode || 'TELEMETRY_GROUNDED';
    } catch (err) {
      responseText.textContent = `[!] Network timeout querying Tactical Copilot: ${err.message}`;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'QUERY AI';
    }
  }
}

// ------------------------------------------------------------------
// 9. VIP MODAL & INVOICE FLOW
// ------------------------------------------------------------------
function setupVipModal() {
  const modal = document.getElementById('vip-modal');
  const openBtn = document.getElementById('open-vip-btn');
  const closeBtn = document.getElementById('modal-close');
  const genInvBtn = document.getElementById('generate-invoice-btn');
  const verifyBtn = document.getElementById('verify-btn');

  if (openBtn) openBtn.onclick = () => modal.classList.remove('hidden');
  if (closeBtn) closeBtn.onclick = () => modal.classList.add('hidden');

  if (genInvBtn) {
    genInvBtn.onclick = async () => {
      genInvBtn.disabled = true;
      genInvBtn.textContent = 'GENERATING INVOICE...';
      try {
        const res = await fetch('/api/v1/billing/create-invoice', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ user_id: currentUserId, tier: 'VIP' }),
        });
        const inv = await res.json();
        currentInvoiceId = inv.invoice_id;

        document.getElementById('inv-amount').textContent = `${inv.expected_amount.toFixed(6)} USDT`;
        document.getElementById('inv-address').textContent = inv.deposit_address;
        document.getElementById('invoice-details').classList.remove('hidden');
        genInvBtn.style.display = 'none';
      } catch (e) {
        alert('Invoice generation failed. Retry.');
        genInvBtn.disabled = false;
        genInvBtn.textContent = 'GENERATE INVOICE';
      }
    };
  }

  if (verifyBtn) {
    verifyBtn.onclick = async () => {
      const txHash = document.getElementById('tx-hash-input').value.trim();
      const statusEl = document.getElementById('verify-status');
      if (!txHash.startsWith('0x') || txHash.length !== 66) {
        statusEl.style.color = '#FF1744';
        statusEl.textContent = 'INVALID ARBITRUM TRANSACTION HASH';
        return;
      }

      statusEl.style.color = '#FFD600';
      statusEl.textContent = 'QUERYING ARBITRUM NODE...';

      try {
        const res = await fetch('/api/v1/billing/verify-tx', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ invoice_id: currentInvoiceId, tx_hash: txHash }),
        });
        const data = await res.json();
        if (data.success) {
          statusEl.style.color = '#00E676';
          statusEl.textContent = 'PAYMENT CONFIRMED! VIP GRANTED.';
          setTimeout(() => {
            modal.classList.add('hidden');
            fetchInitialCockpitState();
          }, 1500);
        } else {
          statusEl.style.color = '#FF1744';
          statusEl.textContent = data.message || 'SETTLEMENT REJECTED';
        }
      } catch (e) {
        statusEl.style.color = '#FF1744';
        statusEl.textContent = 'VERIFICATION RPC TIMEOUT';
      }
    };
  }
}
