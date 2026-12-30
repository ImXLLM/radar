import asyncio
import logging
import os
from typing import Dict, Any, Optional
import aiohttp

from src.core.types import NormalizedTradeEvent
from src.core.billing.subscription_manager import SubscriptionManager
from src.core.wallet_registry import WalletRegistry
from src.core.ai_copilot import TacticalAiCopilot

logger = logging.getLogger("UniversalDispatcher")


class UniversalDispatcher:
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        mini_app_url: str,
        commander_chat_id: Optional[str] = None,
        wallet_registry: Optional[WalletRegistry] = None,
        ai_copilot: Optional[TacticalAiCopilot] = None,
    ):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.mini_app_url = mini_app_url
        self.commander_chat_id = (commander_chat_id or os.getenv("COMMANDER_CHAT_ID", chat_id)).strip()
        self.sub_manager = SubscriptionManager()
        self.wallet_registry = wallet_registry or WalletRegistry()
        self.ai_copilot = ai_copilot

    async def dispatch(self, session: aiohttp.ClientSession, event: NormalizedTradeEvent):
        if not self.bot_token or not self.chat_id:
            logger.info(
                "[MOCK DISPATCH] %s | %s %s | Size: $%.2f | Price: $%.4f",
                event.symbol,
                event.side.value,
                event.entity.handle,
                event.size_usd,
                event.price,
            )
            return

        vip_text = self._format_vip_alert(event)
        free_text = self._format_free_alert(event)

        await self._send_telegram(session, self.chat_id, vip_text, is_vip=True)

    async def dispatch_convergence_alert(self, session: aiohttp.ClientSession, alert: dict):
        if not self.bot_token or not self.chat_id:
            logger.info("[MOCK CONVERGENCE] %s", alert.get("status"))
            return

        text = (
            f"🚨 <b>SMART MONEY CONVERGENCE DETECTED</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Asset:</b> {alert.get('asset')}\n"
            f"<b>Status:</b> {alert.get('badge')}\n"
            f"<b>Total Capital:</b> {alert.get('total_deployed')}\n"
            f"<b>Consensus Entry:</b> {alert.get('avg_entry')}\n"
            f"<b>Historical Hit Rate:</b> {alert.get('hit_rate')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Participating Whales:</b>\n"
        )
        for r in alert.get("table", []):
            text += f"• <code>{r.get('wallet')}</code> | {r.get('size')} | {r.get('leverage')}\n"

        text += f"\n<a href='{self.mini_app_url}'>⚡ OPEN RADAR TERMINAL</a>"
        await self._send_telegram(session, self.chat_id, text, is_vip=True)

    def _format_vip_alert(self, event: NormalizedTradeEvent) -> str:
        icon = "🟢" if event.side.value == "LONG" else "🔴"
        return (
            f"{icon} <b>WHALE ORDER EXECUTED [VIP ALPHA]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Asset:</b> {event.symbol} ({event.category.value})\n"
            f"<b>Action:</b> {event.side.value} {event.leverage:.0f}x\n"
            f"<b>Size:</b> ${event.size_usd:,.2f} USD\n"
            f"<b>Entry:</b> ${event.price:,.4f}\n"
            f"<b>Trader:</b> {event.entity.handle}\n"
            f"<b>Wallet:</b> <code>{event.entity.address}</code>\n"
            f"<b>Protocol:</b> {event.protocol.value}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<a href='{self.mini_app_url}'>⚡ OPEN RADAR TERMINAL</a>"
        )

    def _format_free_alert(self, event: NormalizedTradeEvent) -> str:
        icon = "🟢" if event.side.value == "LONG" else "🔴"
        masked_wallet = event.entity.address[:6] + "... [VIP ONLY]"
        return (
            f"{icon} <b>WHALE ACTIVITY DETECTED [FREE PREVIEW]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Asset:</b> {event.symbol}\n"
            f"<b>Action:</b> {event.side.value} [LEVERAGE HIDDEN]\n"
            f"<b>Size:</b> $[LOCKED - UPGRADE TO VIP]\n"
            f"<b>Wallet:</b> <code>{masked_wallet}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>Upgrade to VIP for unmasked entry prices and real-time alerts.</i>\n\n"
            f"<a href='{self.mini_app_url}'>⚡ UNLOCK FULL RADAR FEED</a>"
        )

    async def _send_telegram(
        self,
        session: aiohttp.ClientSession,
        chat_id: str,
        text: str,
        is_vip: bool = False,
    ):
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        reply_markup = {
            "inline_keyboard": [
                [{"text": "⚡ LAUNCH RADAR COCKPIT", "web_app": {"url": self.mini_app_url}}],
            ]
        }
        if not is_vip:
            reply_markup["inline_keyboard"].append(
                [{"text": "💎 UPGRADE TO VIP (35 USDT)", "web_app": {"url": self.mini_app_url}}]
            )

        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "reply_markup": reply_markup,
        }
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status != 200:
                    logger.warning("Telegram API error: %s", await resp.text())
        except Exception as e:
            logger.error("Failed to dispatch Telegram message: %s", e)

    async def start_command_poller(self):
        if not self.bot_token:
            logger.info("No Telegram Bot Token configured. Poller in mock mode.")
            return

        logger.info("Starting Telegram Command Poller (/ai, /whale, /grant_vip, /revoke_vip, /stats)...")
        offset = 0
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates?offset={offset}&timeout=20"
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=25)) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            for update in data.get("result", []):
                                offset = update["update_id"] + 1
                                msg = update.get("message", {})
                                await self._handle_telegram_message(session, msg)
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error("Poller error: %s", e)
                    await asyncio.sleep(3)

    async def _handle_telegram_message(self, session: aiohttp.ClientSession, msg: dict):
        text = msg.get("text", "").strip()
        chat_id = str(msg.get("chat", {}).get("id", ""))
        sender_id = str(msg.get("from", {}).get("id", ""))

        if not text:
            return

        # 1. /whale <address> Intelligence Dossier (Public/VIP Command)
        if text.startswith("/whale"):
            parts = text.split()
            if len(parts) < 2:
                reply = "<b>Usage:</b> <code>/whale &lt;0x_address&gt;</code>\nExample: <code>/whale 0x4a129d2b2fae5d038e29a993e3dc5f52479e0000</code>"
            else:
                target_addr = parts[1].strip()
                reply = self.wallet_registry.format_dossier_text(target_addr)
            await self._reply_text(session, chat_id, reply)
            return

        # 2. /ai <query> Tactical Quant Copilot (Public/VIP Command)
        if text.startswith("/ai"):
            query_prompt = text[3:].strip()
            if not query_prompt:
                reply = "<b>Usage:</b> <code>/ai &lt;question&gt;</code>\nExample: <code>/ai وضعیت طلا الان چطوره؟</code> or <code>/ai analyze btc</code>"
            else:
                if self.ai_copilot:
                    from src.core.api import radar_state, asset_bias_store
                    ai_res = await self.ai_copilot.query(query_prompt, radar_state, asset_bias_store)
                    reply = f"<b>🤖 TACTICAL COPILOT READOUT</b>\n━━━━━━━━━━━━━━━━━━━━━━━━━━━\n{ai_res['reply']}"
                else:
                    reply = "Tactical Copilot offline."
            await self._reply_text(session, chat_id, reply)
            return

        # 3. Commander Master Administrative Controls (Gated to COMMANDER_CHAT_ID)
        is_commander = (chat_id == self.commander_chat_id) or (sender_id == self.commander_chat_id)

        if text.startswith("/grant_vip"):
            if not is_commander:
                await self._reply_text(session, chat_id, "⛔ <b>UNAUTHORIZED:</b> Commander clearance required.")
                return
            parts = text.split()
            if len(parts) < 2:
                await self._reply_text(session, chat_id, "Usage: <code>/grant_vip &lt;user_id&gt; [days=30]</code>")
                return
            try:
                target_user = int(parts[1])
                days = int(parts[2]) if len(parts) > 2 else 30
                res = self.sub_manager.grant_vip(target_user, days)
                await self._reply_text(session, chat_id, f"✅ <b>VIP GRANTED:</b> User <code>{target_user}</code> for {days} days.")
            except Exception as e:
                await self._reply_text(session, chat_id, f"❌ Error: {e}")
            return

        if text.startswith("/revoke_vip"):
            if not is_commander:
                await self._reply_text(session, chat_id, "⛔ <b>UNAUTHORIZED:</b> Commander clearance required.")
                return
            parts = text.split()
            if len(parts) < 2:
                await self._reply_text(session, chat_id, "Usage: <code>/revoke_vip &lt;user_id&gt;</code>")
                return
            try:
                target_user = int(parts[1])
                self.sub_manager.revoke_subscription(target_user)
                await self._reply_text(session, chat_id, f"🛑 <b>VIP REVOKED:</b> User <code>{target_user}</code> reverted to Free.")
            except Exception as e:
                await self._reply_text(session, chat_id, f"❌ Error: {e}")
            return

        if text.startswith("/stats"):
            if not is_commander:
                await self._reply_text(session, chat_id, "⛔ <b>UNAUTHORIZED:</b> Commander clearance required.")
                return
            try:
                stats = self.sub_manager.get_system_stats()
                rep = (
                    "📊 <b>RADAR COMMAND TELEMETRY</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<b>Total Users:</b> {stats['total_users']}\n"
                    f"<b>Active VIPs:</b> {stats['active_vips']}\n"
                    f"<b>Pending Invoices:</b> {stats['pending_invoices']}\n"
                    f"<b>Total USDT Collected:</b> ${stats['total_usdt_collected']:,.2f}\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━"
                )
                await self._reply_text(session, chat_id, rep)
            except Exception as e:
                await self._reply_text(session, chat_id, f"❌ Error: {e}")
            return

    async def _reply_text(self, session: aiohttp.ClientSession, chat_id: str, text: str):
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                pass
        except Exception:
            pass
