/**
 * KAIROS-SOLO // TELEGRAM MINI APP CONTROLLER (web/app.js)
 * High-performance Vanilla JS HUD client:
 * - Initializes Telegram WebApp SDK, sets theme, requests full expansion.
 * - Haptic feedback integration on interactive controls.
 * - Polls /api/v1/hud/state every 2 seconds with background document throttling.
 * - Pure HTML5 Canvas sparkline rendering for live mark-to-market equity trajectory.
 */

// Initialize Telegram WebApp SDK if present
const tg = window.Telegram ? window.Telegram.WebApp : null;

if (tg) {
  try {
    tg.ready();
    tg.expand();
    if (tg.setHeaderColor) tg.setHeaderColor("#0B0E14");
    if (tg.setBackgroundColor) tg.setBackgroundColor("#0B0E14");
  } catch (e) {
    console.debug("Telegram WebApp init:", e);
  }
}

function triggerHaptic(type = "medium") {
  if (tg && tg.HapticFeedback) {
    try {
      tg.HapticFeedback.impactOccurred(type);
    } catch (e) {}
  }
}

// State cache & Equity history for Sparkline canvas
let equityHistory = [100.0, 100.1, 100.15, 100.25, 100.2, 100.35, 100.45, 100.55];

// DOM Elements
const elBalance = document.getElementById("walletBalance");
const elEquity = document.getElementById("accountEquity");
const elPnl = document.getElementById("activePnl");
const elMargin = document.getElementById("marginRatio");
const elUtilPct = document.getElementById("utilizationPct");
const elUtilFill = document.getElementById("utilizationFill");
const elModeBadge = document.getElementById("modeBadge");
const elBtnAutoText = document.getElementById("btnAutoText");
const elClock = document.getElementById("clockSync");
const canvas = document.getElementById("equityChart");
const ctx = canvas ? canvas.getContext("2d") : null;

function updateClock() {
  const now = new Date();
  if (elClock) {
    elClock.innerText = now.toTimeString().split(" ")[0] + " UTC";
  }
}
setInterval(updateClock, 1000);
updateClock();

// Pure Canvas Sparkline Renderer
function drawEquityTrajectory() {
  if (!ctx || !canvas) return;

  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  if (equityHistory.length < 2) return;

  const minVal = Math.min(...equityHistory) * 0.999;
  const maxVal = Math.max(...equityHistory) * 1.001;
  const range = maxVal - minVal || 1.0;

  // Grid line
  ctx.strokeStyle = "#1e293b";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, h * 0.5);
  ctx.lineTo(w, h * 0.5);
  ctx.stroke();

  // Trajectory curve
  ctx.strokeStyle = "#00FFA3";
  ctx.lineWidth = 2;
  ctx.beginPath();

  const step = w / (equityHistory.length - 1);
  equityHistory.forEach((val, idx) => {
    const x = idx * step;
    const y = h - ((val - minVal) / range) * (h - 20) - 10;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // Area fill under curve
  ctx.lineTo(w, h);
  ctx.lineTo(0, h);
  ctx.closePath();
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, "rgba(0, 255, 163, 0.25)");
  grad.addColorStop(1, "rgba(0, 255, 163, 0.0)");
  ctx.fillStyle = grad;
  ctx.fill();
}

// Tactical Risk Controller
let currentMargin = 10;
let currentLeverage = 20;

function updateRiskBadge() {
  const b = document.getElementById("activeRiskBadge");
  if (b) b.innerText = `$${currentMargin} / ${currentLeverage}x`;
}

async function sendRiskSettings(margin, leverage) {
  triggerHaptic("medium");
  currentMargin = margin;
  currentLeverage = leverage;
  updateRiskBadge();

  const initData = tg && tg.initData ? tg.initData : "";
  try {
    await fetch("/api/v1/hud/settings", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": initData,
      },
      body: JSON.stringify({ risk_margin_usd: margin, risk_leverage: leverage }),
    });
  } catch (e) {
    console.debug("Risk update error:", e);
  }
}

// Bind Pills
document.querySelectorAll("#marginPills .pill-btn").forEach((btn) => {
  btn.addEventListener("click", (e) => {
    document.querySelectorAll("#marginPills .pill-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const m = parseFloat(btn.getAttribute("data-margin"));
    sendRiskSettings(m, currentLeverage);
  });
});

document.querySelectorAll("#leveragePills .pill-btn").forEach((btn) => {
  btn.addEventListener("click", (e) => {
    document.querySelectorAll("#leveragePills .pill-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const lev = parseFloat(btn.getAttribute("data-lev"));
    sendRiskSettings(currentMargin, lev);
  });
});

// State Poll Worker
async function fetchHudState() {
  if (document.hidden) return; // Throttle when app is minimized

  try {
    const res = await fetch("/api/v1/hud/state");
    if (!res.ok) return;
    const data = await res.json();

    if (elBalance) elBalance.innerText = `$${data.wallet_balance.toFixed(2)}`;
    if (elEquity) elEquity.innerText = `$${data.equity.toFixed(2)}`;

    const pnl = data.unrealized_pnl || 0.0;
    const pnlSign = pnl >= 0 ? "+" : "";
    if (elPnl) {
      elPnl.innerText = `${pnlSign}$${pnl.toFixed(2)}`;
      elPnl.className = pnl >= 0 ? "metric-value pnl-pos" : "metric-value pnl-neg";
    }

    if (elMargin) {
      elMargin.innerText = `$${data.used_margin.toFixed(2)} / $${data.free_margin.toFixed(2)}`;
    }

    // Margin Utilization %
    const total = data.equity || 100.0;
    const utilPct = total > 0 ? (data.used_margin / total) * 100.0 : 0.0;
    if (elUtilPct) elUtilPct.innerText = `${utilPct.toFixed(1)}%`;
    if (elUtilFill) elUtilFill.style.width = `${Math.min(100, utilPct)}%`;

    // Autopilot indicator
    if (elModeBadge && elBtnAutoText) {
      if (data.autopilot) {
        elModeBadge.innerText = "AUTOPILOT: ON";
        elModeBadge.style.color = "#00FFA3";
        elBtnAutoText.innerText = "AUTOPILOT: ON";
      } else {
        elModeBadge.innerText = "AUTOPILOT: OFF";
        elModeBadge.style.color = "#FFB800";
        elBtnAutoText.innerText = "AUTOPILOT: OFF";
      }
    }

    // Append to equity history
    if (data.equity) {
      equityHistory.push(data.equity);
      if (equityHistory.length > 20) equityHistory.shift();
      drawEquityTrajectory();
    }
  } catch (e) {
    console.debug("HUD poll err:", e);
  }
}

// Action Dispatcher
async function dispatchHudAction(actionName) {
  triggerHaptic("heavy");

  const initData = tg && tg.initData ? tg.initData : "";
  try {
    const res = await fetch("/api/v1/hud/action", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": initData,
      },
      body: JSON.stringify({ action: actionName }),
    });
    const data = await res.json();
    if (data.status === "OK") {
      fetchHudState();
    } else {
      alert(data.message || "Action not permitted");
    }
  } catch (e) {
    console.error("Action error:", e);
  }
}

// Bind Buttons
document.getElementById("btnAutopilot")?.addEventListener("click", () => dispatchHudAction("toggle_autopilot"));
document.getElementById("btnForceScan")?.addEventListener("click", () => dispatchHudAction("manual_scan"));
document.getElementById("btnEmergencyLiq")?.addEventListener("click", () => dispatchHudAction("emergency_close"));

// Initial boot
drawEquityTrajectory();
fetchHudState();
setInterval(fetchHudState, 2000);
