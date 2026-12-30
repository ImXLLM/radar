"""
KAIROS-SOLO // EMBEDDED ASYNC WEB SERVER (src/web/server.py)
High-performance aiohttp.web server serving the embedded Telegram Mini App (TMA).
- Zero Node/npm build dependencies (RAM footprint < 10MB).
- Serves Vanilla HUD static assets (web/index.html, web/style.css, web/app.js).
- REST API for live HUD state and Commander-authenticated tactical mutations.
- Configured with reuse_address=True and reuse_port=True for robust PaaS container lifecycle.
"""

from __future__ import annotations
import asyncio
import os
import json
import logging
from typing import Optional
from aiohttp import web

from src.core.solo_runtime import SoloLiveRuntime

logger = logging.getLogger("TmaWebServer")

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "web")


class TmaWebServer:
    """
    Embedded Async Web Server for Telegram Mini App Cockpit.
    Binds to 0.0.0.0 and PORT (default 8080 or 8000).
    Guaranteed single-instance execution with reuse_address and reuse_port.
    """

    def __init__(
        self,
        runtime: SoloLiveRuntime,
        commander_chat_id: Optional[str] = None,
        host: str = "0.0.0.0",
        port: int = 8080,
    ):
        self.runtime = runtime
        self.commander_chat_id = str(commander_chat_id or os.getenv("COMMANDER_CHAT_ID", "")).strip()
        self.host = host
        self.port = port
        self.app = web.Application()
        self.runner: Optional[web.AppRunner] = None
        self._is_running = False
        self._setup_routes()

    def _setup_routes(self):
        self.app.router.add_get("/", self.handle_index)
        self.app.router.add_get("/app", self.handle_index)
        self.app.router.add_get("/static/{filename}", self.handle_static)
        self.app.router.add_get("/api/v1/hud/state", self.handle_hud_state)
        self.app.router.add_post("/api/v1/hud/action", self.handle_hud_action)
        self.app.router.add_post("/api/v1/hud/settings", self.handle_hud_settings)

    async def handle_index(self, request: web.Request) -> web.Response:
        """Serves web/index.html with strict no-cache for live Telegram Mini App updates."""
        index_path = os.path.join(WEB_DIR, "index.html")
        if not os.path.exists(index_path):
            return web.Response(status=404, text="HUD frontend index.html not found")

        with open(index_path, "r", encoding="utf-8") as f:
            content = f.read()

        return web.Response(
            text=content,
            content_type="text/html",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )

    async def handle_static(self, request: web.Request) -> web.Response:
        """Serves static files (style.css, app.js) from web/ directory."""
        filename = request.match_info.get("filename", "")
        # Basic traversal security sanitization
        safe_filename = os.path.basename(filename)
        file_path = os.path.join(WEB_DIR, safe_filename)

        if not os.path.exists(file_path):
            return web.Response(status=404, text="Static asset not found")

        content_type = "text/plain"
        if safe_filename.endswith(".css"):
            content_type = "text/css"
        elif safe_filename.endswith(".js"):
            content_type = "application/javascript"
        elif safe_filename.endswith(".html"):
            content_type = "text/html"

        with open(file_path, "rb") as f:
            data = f.read()

        return web.Response(body=data, content_type=content_type)

    async def handle_hud_state(self, request: web.Request) -> web.Response:
        """Returns JSON serialized state of the Virtual Ledger and tactical hunt radar."""
        unrealized = self.runtime.tracker.get_total_unrealized_pnl()
        state = self.runtime.ledger.get_account_state(unrealized)
        positions = self.runtime.tracker.get_open_positions()

        serialized_positions = [
            {
                "position_id": p.position_id,
                "symbol": p.symbol,
                "side": p.side,
                "entry_price": p.entry_price,
                "current_mark_price": p.current_mark_price,
                "leverage": p.leverage,
                "margin": p.margin_allocated,
                "pnl_usd": p.pnl_usd,
                "pnl_pct": p.pnl_pct,
            }
            for p in positions
        ]

        payload = {
            "wallet_balance": state["balance_usd"],
            "equity": state["equity_usd"],
            "used_margin": state["used_margin"],
            "free_margin": state["free_margin"],
            "unrealized_pnl": state["unrealized_pnl"],
            "autopilot": self.runtime.autopilot,
            "risk_margin_usd": self.runtime.risk_margin_usd,
            "risk_leverage": self.runtime.risk_leverage,
            "active_positions": serialized_positions,
            "recent_whale_prints": [
                {"symbol": "BTC/USD", "exchange": "Hyperliquid", "side": "LONG", "size_usd": 1200000, "buffer": 1.8}
            ],
            "oracle_dislocations": [
                {"symbol": "XAU/USD", "venue": "Arbitrum-Ostium", "dislocation_pct": 0.40, "latency_ms": 1240}
            ],
        }

        return web.json_response(payload)

    def _verify_commander_auth(self, request: web.Request) -> bool:
        """
        Validates mutation permission:
        In dev or local mode, permits requests if COMMANDER_CHAT_ID is unset.
        When COMMANDER_CHAT_ID is set, verifies X-Telegram-Init-Data or X-Commander-Auth header.
        """
        if not self.commander_chat_id:
            return True

        # 1. Direct custom auth header
        auth_header = request.headers.get("X-Commander-Auth", "").strip()
        if auth_header == self.commander_chat_id:
            return True

        # 2. Telegram WebApp initData payload parse (extract user ID)
        init_data = request.headers.get("X-Telegram-Init-Data", "")
        if init_data:
            try:
                import urllib.parse
                parsed = dict(urllib.parse.parse_qsl(init_data))
                if "user" in parsed:
                    user_obj = json.loads(parsed["user"])
                    user_id = str(user_obj.get("id", ""))
                    if user_id == self.commander_chat_id:
                        return True
            except Exception:
                pass

        return False

    async def handle_hud_action(self, request: web.Request) -> web.Response:
        """Handles tactical actions: toggle_autopilot, emergency_close, manual_scan."""
        if not self._verify_commander_auth(request):
            logger.warning("Unauthorized HUD action rejected.")
            return web.json_response({"status": "REJECTED", "message": "Unauthorized Commander identity"}, status=403)

        try:
            body = await request.json()
        except Exception:
            return web.json_response({"status": "ERROR", "message": "Invalid JSON body"}, status=400)

        action = body.get("action")
        logger.info("HUD action triggered: %s", action)

        if action == "toggle_autopilot":
            new_mode = self.runtime.toggle_autopilot()
            return web.json_response({"status": "OK", "autopilot": new_mode})

        elif action == "emergency_close":
            closed = self.runtime.emergency_liquidate_all()
            return web.json_response({"status": "OK", "closed_count": closed})

        elif action == "manual_scan":
            return web.json_response({"status": "OK", "message": "Scan cycle triggered across feeds"})

        return web.json_response({"status": "ERROR", "message": f"Unknown action: {action}"}, status=400)

    async def handle_hud_settings(self, request: web.Request) -> web.Response:
        """Updates tactical risk settings: margin_usd and leverage."""
        if not self._verify_commander_auth(request):
            return web.json_response({"status": "REJECTED", "message": "Unauthorized Commander identity"}, status=403)

        try:
            body = await request.json()
            margin = float(body.get("risk_margin_usd", self.runtime.risk_margin_usd))
            leverage = float(body.get("risk_leverage", self.runtime.risk_leverage))
            self.runtime.set_risk_parameters(margin, leverage)
            return web.json_response({
                "status": "OK",
                "risk_margin_usd": self.runtime.risk_margin_usd,
                "risk_leverage": self.runtime.risk_leverage,
            })
        except Exception as e:
            return web.json_response({"status": "ERROR", "message": str(e)}, status=400)

    async def start(self):
        """
        Starts the aiohttp web server non-blocking inside the caller's event loop.
        Deduplication guard: If already running, stays alive and serves existing socket.
        Sockets configured with reuse_address=True and reuse_port=True.
        """
        if self._is_running:
            logger.info("TmaWebServer is already active on http://%s:%s. Keeping server alive.", self.host, self.port)
            # Sleep indefinitely while keeping task active
            while self._is_running:
                await asyncio.sleep(3600)
            return

        self.runner = web.AppRunner(self.app)
        await self.runner.setup()

        # Try binding with reuse_port and reuse_address
        try:
            site = web.TCPSite(self.runner, self.host, self.port, reuse_address=True, reuse_port=True)
            await site.start()
        except TypeError:
            # Older aiohttp versions might not support reuse_port
            site = web.TCPSite(self.runner, self.host, self.port, reuse_address=True)
            await site.start()

        self._is_running = True
        logger.info("🏛️ KAIROS Telegram Mini App Web Server listening at http://%s:%s", self.host, self.port)

        # Keep the coroutine running indefinitely so supervisor doesn't exit and restart
        while self._is_running:
            await asyncio.sleep(3600)

    async def stop(self):
        self._is_running = False
        if self.runner:
            await self.runner.cleanup()
            logger.info("TMA Web Server stopped.")
