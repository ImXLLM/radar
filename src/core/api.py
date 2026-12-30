import asyncio
import json
import logging
import os
from typing import Set, Dict, Any, List, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, Header, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from src.core.billing.subscription_manager import SubscriptionManager
from src.core.billing.payment_gateway import PaymentGateway
from src.core.trap_engine import TrapEngine
from src.core.tma_auth import validate_init_data, TmaAuthError
from src.core.wallet_registry import WalletRegistry
from src.core.ai_context import TacticalContextBuilder
from src.core.ai_copilot import TacticalAiCopilot

logger = logging.getLogger("APIBoot")

app = FastAPI(title="Smart Money Radar TMA Bridge", version="2.5.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Core Services & AI Copilot
sub_manager = SubscriptionManager()
payment_gw = PaymentGateway(sub_manager)
trap_engine = TrapEngine()
wallet_registry = WalletRegistry()
context_builder = TacticalContextBuilder(wallet_registry)
ai_copilot = TacticalAiCopilot(wallet_registry, context_builder)

active_connections: Set[WebSocket] = set()

# Supported 10-Asset Matrix
SUPPORTED_ASSETS = ["BTC", "ETH", "BNB", "SOL", "XAUUSD", "US100", "US30", "EURUSD", "GBPUSD", "USDCAD"]

# Per-Asset Real-Time Bias & Net Capital Store
asset_bias_store: Dict[str, Dict[str, Any]] = {
    "ALL": {
        "short_pct": 52,
        "short_val": "$2.12B",
        "long_pct": 48,
        "long_val": "$1.98B",
        "net_notional": "$4.10B",
        "convergence_count_24h": 14,
        "posture": "BALANCED MACRO ROTATION",
    },
    "BTC": {
        "short_pct": 58,
        "short_val": "$993M",
        "long_pct": 42,
        "long_val": "$718M",
        "net_notional": "$1.71B",
        "convergence_count_24h": 4,
        "posture": "AGGRESSIVE DISTRIBUTION",
    },
    "ETH": {
        "short_pct": 52,
        "short_val": "$410M",
        "long_pct": 48,
        "long_val": "$380M",
        "net_notional": "$790M",
        "convergence_count_24h": 3,
        "posture": "BALANCED CARRY",
    },
    "BNB": {
        "short_pct": 45,
        "short_val": "$95M",
        "long_pct": 55,
        "long_val": "$115M",
        "net_notional": "$210M",
        "convergence_count_24h": 1,
        "posture": "STEADY ACCUMULATION",
    },
    "SOL": {
        "short_pct": 39,
        "short_val": "$180M",
        "long_pct": 61,
        "long_val": "$280M",
        "net_notional": "$460M",
        "convergence_count_24h": 2,
        "posture": "MOMENTUM SQUEEZE LONG",
    },
    "XAUUSD": {
        "short_pct": 24,
        "short_val": "$65M",
        "long_pct": 76,
        "long_val": "$210M",
        "net_notional": "$275M",
        "convergence_count_24h": 2,
        "posture": "INSTITUTIONAL ACCUMULATION",
    },
    "US100": {
        "short_pct": 62,
        "short_val": "$145M",
        "long_pct": 38,
        "long_val": "$88M",
        "net_notional": "$233M",
        "convergence_count_24h": 1,
        "posture": "TECH RISK-OFF SKEW",
    },
    "US30": {
        "short_pct": 55,
        "short_val": "$120M",
        "long_pct": 45,
        "long_val": "$98M",
        "net_notional": "$218M",
        "convergence_count_24h": 1,
        "posture": "ROTATIONAL DEFENSIVE",
    },
    "EURUSD": {
        "short_pct": 68,
        "short_val": "$80M",
        "long_pct": 32,
        "long_val": "$38M",
        "net_notional": "$118M",
        "convergence_count_24h": 0,
        "posture": "DOLLAR STRENGTH CARRY",
    },
    "GBPUSD": {
        "short_pct": 59,
        "short_val": "$72M",
        "long_pct": 41,
        "long_val": "$50M",
        "net_notional": "$122M",
        "convergence_count_24h": 0,
        "posture": "BREAKDOWN DRIFT",
    },
    "USDCAD": {
        "short_pct": 35,
        "short_val": "$40M",
        "long_pct": 65,
        "long_val": "$75M",
        "net_notional": "$115M",
        "convergence_count_24h": 0,
        "posture": "COMMODITY FX LONG",
    },
}

# Live In-Memory State Store
radar_state: Dict[str, Any] = {
    "live_feed": [],
    "convergence": {
        "status": "[!] SCANNING NETWORK // 10 ASSETS ACTIVE",
        "asset": "MONITORING 10 DOMAINS",
        "badge": "AWAITING CONVERGENCE",
        "total_deployed": "$0 USD",
        "avg_entry": "$0.00",
        "table": [],
        "hit_rate": "84.2%",
    },
    "trap_radar": {
        "traps": trap_engine.get_traps("ALL"),
    },
    "market_bias": asset_bias_store["ALL"],
}


async def validate_tma_session(x_telegram_init_data: Optional[str] = Header(None)) -> Optional[int]:
    env = os.getenv("ENV", "production").strip().lower()
    if not x_telegram_init_data:
        if env == "development":
            return None
        return None

    try:
        session = validate_init_data(x_telegram_init_data)
        user_info = session.get("user", {})
        return user_info.get("id")
    except TmaAuthError as e:
        if env == "development":
            return None
        raise HTTPException(status_code=401, detail=f"Invalid Telegram Mini App Auth: {e}")


def mask_data_for_free_tier(state_copy: dict) -> dict:
    masked_feed = []
    for item in state_copy.get("live_feed", []):
        m = dict(item)
        m["entry"] = "$[LOCKED - VIP]"
        m["size"] = "$[LOCKED]"
        m["whale"] = item["whale"][:6] + "... [VIP ONLY]"
        masked_feed.append(m)

    masked_conv = dict(state_copy.get("convergence", {}))
    if masked_conv.get("table"):
        masked_conv["avg_entry"] = "$[LOCKED - VIP]"
        masked_conv["total_deployed"] = "$[LOCKED - VIP]"
        masked_table = []
        for row in masked_conv["table"]:
            r = dict(row)
            r["wallet"] = r["wallet"][:6] + "... [VIP]"
            r["size"] = "$[LOCKED]"
            masked_table.append(r)
        masked_conv["table"] = masked_table

    return {
        "live_feed": masked_feed,
        "convergence": masked_conv,
        "trap_radar": state_copy.get("trap_radar", {}),
        "market_bias": state_copy.get("market_bias", {}),
        "is_vip": False,
    }


def update_live_feed(trade_card: dict):
    feed: List = radar_state["live_feed"]
    feed.insert(0, trade_card)
    if len(feed) > 50:
        feed.pop()


def update_convergence_state(payload: dict):
    radar_state["convergence"] = payload


# -------------------------------------------------------------
# REST API: COCKPIT & SCREENS 1-4
# -------------------------------------------------------------
@app.get("/api/v1/radar/cards")
async def get_radar_cards(
    user_id: Optional[int] = Query(None),
    asset: Optional[str] = Query(None),
    auth_user_id: Optional[int] = Depends(validate_tma_session),
):
    effective_user_id = auth_user_id or user_id
    is_user_vip = sub_manager.is_vip(effective_user_id) if effective_user_id else False

    state = dict(radar_state)
    target = asset.upper().replace("/", "") if asset and asset.upper() != "ALL" else "ALL"

    if target != "ALL":
        filtered_feed = [
            f for f in state["live_feed"]
            if target in f.get("filter", "").upper() or target in f.get("asset", "").upper().replace("/", "")
        ]
        state["live_feed"] = filtered_feed
        state["trap_radar"] = {"traps": trap_engine.get_traps(target)}
        state["market_bias"] = asset_bias_store.get(target, asset_bias_store["ALL"])
    else:
        state["trap_radar"] = {"traps": trap_engine.get_traps("ALL")}
        state["market_bias"] = asset_bias_store["ALL"]

    if is_user_vip:
        state["is_vip"] = True
        return state
    else:
        return mask_data_for_free_tier(state)


@app.get("/api/v1/radar/feed")
async def get_radar_feed(
    asset: Optional[str] = Query("ALL"),
    user_id: Optional[int] = Query(None),
    auth_user_id: Optional[int] = Depends(validate_tma_session),
):
    effective_user_id = auth_user_id or user_id
    is_user_vip = sub_manager.is_vip(effective_user_id) if effective_user_id else False
    feed = radar_state["live_feed"]

    if asset and asset.upper() != "ALL":
        target = asset.upper().replace("/", "")
        feed = [
            f for f in feed
            if target in f.get("filter", "").upper() or target in f.get("asset", "").upper().replace("/", "")
        ]

    if not is_user_vip:
        masked = []
        for item in feed:
            m = dict(item)
            m["entry"] = "$[LOCKED - VIP]"
            m["size"] = "$[LOCKED]"
            masked.append(m)
        return {"feed": masked, "asset": asset.upper(), "is_vip": False}

    return {"feed": feed, "asset": asset.upper(), "is_vip": True}


@app.get("/api/v1/radar/traps")
async def get_traps(asset: Optional[str] = Query("ALL")):
    target = asset.upper().replace("/", "") if asset else "ALL"
    traps = trap_engine.get_traps(target)
    return {
        "asset": target,
        "title": f"INSTITUTIONAL TRAP RADAR // {target}",
        "traps": traps,
    }


@app.get("/api/v1/radar/bias")
async def get_market_bias(asset: Optional[str] = Query("ALL")):
    target = asset.upper().replace("/", "") if asset else "ALL"
    bias = asset_bias_store.get(target, asset_bias_store["ALL"])
    return {
        "asset": target,
        "title": f"// NET CAPITAL POSTURE & INSTITUTIONAL BIAS // {target}",
        "short_pct": bias["short_pct"],
        "short_val": bias["short_val"],
        "long_pct": bias["long_pct"],
        "long_val": bias["long_val"],
        "net_notional": bias.get("net_notional", "$100M"),
        "convergence_count_24h": bias.get("convergence_count_24h", 0),
        "posture": bias["posture"],
    }


# -------------------------------------------------------------
# TACTICAL AI COPILOT ENDPOINT
# -------------------------------------------------------------
class AiQueryRequest(BaseModel):
    query: str
    asset: Optional[str] = "ALL"


@app.post("/api/v1/radar/ai/query")
async def ai_query_endpoint(
    req: AiQueryRequest,
    auth_user_id: Optional[int] = Depends(validate_tma_session),
):
    """
    Tactical Quant AI Copilot Query.
    Provides zero-hallucination analysis grounded in live radar telemetry.
    """
    res = await ai_copilot.query(
        user_prompt=req.query,
        radar_state=radar_state,
        asset_bias_store=asset_bias_store,
        target_asset=req.asset,
    )
    return res


# -------------------------------------------------------------
# BILLING ENDPOINTS (USDT Arbitrum)
# -------------------------------------------------------------
class InvoiceRequest(BaseModel):
    user_id: int
    tier: str = "VIP"


class SettleRequest(BaseModel):
    invoice_id: str
    tx_hash: str


@app.post("/api/v1/billing/create-invoice")
async def create_invoice_endpoint(req: InvoiceRequest):
    inv = payment_gw.create_invoice(user_id=req.user_id, tier=req.tier)
    return {
        "invoice_id": inv.invoice_id,
        "amount_usd": inv.amount_usd,
        "expected_amount": inv.expected_amount,
        "token": inv.token,
        "network": inv.network,
        "deposit_address": inv.deposit_address,
        "expires_at": inv.expires_at,
    }


@app.post("/api/v1/billing/verify-tx")
async def verify_tx_endpoint(req: SettleRequest):
    res = await payment_gw.verify_and_settle(req.invoice_id, req.tx_hash)
    if res["success"]:
        return JSONResponse(status_code=200, content=res)
    return JSONResponse(status_code=400, content=res)


# -------------------------------------------------------------
# WEBSOCKET STREAMING
# -------------------------------------------------------------
@app.websocket("/ws/stream")
async def websocket_stream(websocket: WebSocket, user_id: Optional[int] = Query(None)):
    await websocket.accept()
    active_connections.add(websocket)
    logger.info("TMA WebSocket connected (user: %s). Active: %d", user_id, len(active_connections))

    is_user_vip = sub_manager.is_vip(user_id) if user_id else False

    try:
        initial_data = radar_state if is_user_vip else mask_data_for_free_tier(radar_state)
        await websocket.send_text(json.dumps({"type": "SNAPSHOT", "data": initial_data}))
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        active_connections.remove(websocket)


async def broadcast_market_event(event_type: str, payload: dict):
    if not active_connections:
        return
    msg = json.dumps({"type": event_type, "data": payload})
    for ws in list(active_connections):
        try:
            await ws.send_text(msg)
        except Exception:
            active_connections.remove(ws)


frontend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(os.path.join(frontend_dir, "index.html"))
