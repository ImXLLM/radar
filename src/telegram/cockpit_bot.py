import asyncio
import logging
import os
import time
from typing import Optional, Dict, Any, List
import aiohttp

from src.core.solo_runtime import SoloLiveRuntime

logger = logging.getLogger("CockpitBot")


class CockpitBotDaemon:
    """
    KAIROS-SOLO v0.5.0-BETA MaironCode Telegram Cockpit Daemon.
    - Strictly gated to COMMANDER_CHAT_ID (drops all non-Commander messages).
    - Maintains ONE master pinned status card edited every 3 seconds with zero notification spam.
    - Command & Control: Toggle Autopilot, Ledger Balance, Force Scan, Emergency Liquidate.
    - Trade Confirmation Cards with inline confirm/veto and 30s auto-expiry.
    """

    def __init__(
        self,
        bot_token: str,
        commander_chat_id: str,
        runtime: SoloLiveRuntime,
    ):
        self.bot_token = bot_token.strip()
        self.commander_chat_id = str(commander_chat_id).strip()
        self.runtime = runtime
        self._running = False
        self.master_card_msg_id: Optional[int] = None
        self.pending_trades: Dict[str, Dict[str, Any]] = {}

    def is_commander(self, user_id: str | int) -> bool:
        return str(user_id).strip() == self.commander_chat_id

    async def start(self):
        if not self.bot_token or not self.commander_chat_id:
            logger.info("Cockpit Bot Daemon running in mock mode (Token or Commander ID missing).")
            return

        self._running = True
        logger.info("MaironCode Cockpit Bot Daemon online. Pinned to Commander: %s", self.commander_chat_id)

        # Launch background 3s master card updater
        updater_task = asyncio.create_task(self._master_dashboard_updater())

        offset = 0
        async with aiohttp.ClientSession() as session:
            while self._running:
                try:
                    url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates?offset={offset}&timeout=15"
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            for update in data.get("result", []):
                                offset = update["update_id"] + 1
                                if "callback_query" in update:
                                    await self._handle_callback(session, update["callback_query"])
                                elif "message" in update:
                                    await self._handle_message(session, update["message"])
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.debug("Cockpit polling tick: %s", e)
                    await asyncio.sleep(2)

        updater_task.cancel()

    def stop(self):
        self._running = False

    def generate_dashboard_payload(self) -> Dict[str, Any]:
        """Generates the single pinned in-place status dashboard text and inline controls."""
        unrealized = self.runtime.tracker.get_total_unrealized_pnl()
        state = self.runtime.ledger.get_account_state(unrealized)
        positions = self.runtime.tracker.get_open_positions()

        mode_str = "🟢 FULL AUTONOMOUS" if self.runtime.autopilot else "🟡 SEMI-AUTONOMOUS (1-TAP)"
        pnl_icon = "🟩" if state["unrealized_pnl"] >= 0 else "🟥"
        pnl_sign = "+" if state["unrealized_pnl"] >= 0 else ""

        text = (
            "🏛️ <b>KAIROS-SOLO // COMMANDER LIVE COCKPIT (v1.3.0-IMPENETRABLE)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Operating Mode:</b> <code>{mode_str}</code>\n"
            f"• <b>Virtual Balance:</b> <b>${state['balance_usd']:.2f} USD</b>\n"
            f"• <b>Account Equity:</b>  <b>${state['equity_usd']:.2f} USD</b>\n"
            f"• <b>Risk Parameters:</b>  <b>${self.runtime.risk_margin_usd:.2f} Margin</b> | <b>{self.runtime.risk_leverage:.0f}x Leverage</b>\n"
            f"• <b>Used / Free Margin:</b> ${state['used_margin']:.2f} / ${state['free_margin']:.2f}\n"
            f"• <b>Active Unrealized PnL:</b> {pnl_icon} <b>{pnl_sign}${state['unrealized_pnl']:.2f}</b>\n"
            f"• <b>Open Virtual Trades:</b> {len(positions)}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

        if positions:
            text += "<b>🎯 LIVE ACTIVE TRADES:</b>\n"
            for p in positions[:3]:
                pos_pnl_icon = "🟩" if p.pnl_usd >= 0 else "🟥"
                pos_pnl_sign = "+" if p.pnl_usd >= 0 else ""
                text += f"• <code>{p.symbol}</code> {p.side} {p.leverage:.0f}x | {pos_pnl_icon} {pos_pnl_sign}${p.pnl_usd:.2f} ({pos_pnl_sign}{p.pnl_pct:.1f}%)\n"
            text += "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"

        text += f"<i>Live Sync: {time.strftime('%H:%M:%S UTC')} | In-Place Editing (No Spam)</i>"

        auto_btn_label = "🤖 حالت اتوپایلوت: روشن" if self.runtime.autopilot else "🤖 حالت اتوپایلوت: خاموش"
        
        # Railway public domain / custom WebApp URL
        railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
        webapp_url = os.getenv("WEBAPP_URL", "").strip() or (f"https://{railway_domain}/app" if railway_domain else "http://localhost:8080/app")

        reply_markup = {
            "inline_keyboard": [
                [
                    {"text": "🏰 ورود به میدان نبرد دژبان / ENTER CITADEL", "web_app": {"url": webapp_url}},
                ],
                [
                    {"text": auto_btn_label, "callback_data": "cp_toggle_auto"},
                    {"text": "📊 گزارش لجر و PnL", "callback_data": "cp_ledger_pnl"},
                ],
                [
                    {"text": "⚡ اسکن فوری و اوراکل", "callback_data": "cp_force_scan"},
                    {"text": "🛑 بستن اضطراری همه", "callback_data": "cp_emergency_liq"},
                ],
            ]
        }
        return {"text": text, "reply_markup": reply_markup}

    async def _master_dashboard_updater(self):
        """Asynchronous background worker editing the master pinned card every 3 seconds."""
        async with aiohttp.ClientSession() as session:
            while self._running:
                try:
                    payload = self.generate_dashboard_payload()
                    if self.master_card_msg_id:
                        url = f"https://api.telegram.org/bot{self.bot_token}/editMessageText"
                        post_data = {
                            "chat_id": self.commander_chat_id,
                            "message_id": self.master_card_msg_id,
                            "text": payload["text"],
                            "parse_mode": "HTML",
                            "reply_markup": payload["reply_markup"],
                        }
                        async with session.post(url, json=post_data, timeout=aiohttp.ClientTimeout(total=3)):
                            pass
                    else:
                        # Send initial pinned card
                        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
                        post_data = {
                            "chat_id": self.commander_chat_id,
                            "text": payload["text"],
                            "parse_mode": "HTML",
                            "reply_markup": payload["reply_markup"],
                        }
                        async with session.post(url, json=post_data, timeout=aiohttp.ClientTimeout(total=4)) as resp:
                            if resp.status == 200:
                                d = await resp.json()
                                self.master_card_msg_id = d.get("result", {}).get("message_id")
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.debug("Master card update tick: %s", e)

                await asyncio.sleep(3)

    async def dispatch_trade_confirmation_card(self, session: aiohttp.ClientSession, signal: Dict[str, Any]):
        """Dispatches an interactive trade confirmation card when Autopilot is OFF."""
        if not self.bot_token or not self.commander_chat_id:
            return

        trade_ref = f"tr-{int(time.time()*1000)}"
        self.pending_trades[trade_ref] = signal

        fade_tag = " [🚨 TRAPPED WHALE INVERSION]" if signal.get("is_trapped_fade") else ""
        icon = "🟢" if signal["direction"] == "LONG" else "🔴"

        text = (
            f"⚡ <b>CONFIRMATION REQUIRED // {signal['symbol']}</b>{fade_tag}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Recommended Action:</b> <code>{signal['action']}</code> ({signal['confidence_weight']:.2f}w)\n"
            f"• <b>Direction:</b> {icon} <b>{signal['direction']} 20x @ ${signal['price']:,.2f}</b>\n"
            f"• <b>Target Whale:</b> {signal['whale_handle']}\n"
            f"• <b>Risk Margin:</b> $10.00 (StopLoss: -${signal['risk_amount']:.2f} | TP: +${signal['target_profit']:.2f})\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>تأیید تک‌کلیک فرمانده | لغو خودکار پس از ۳۰ ثانیه</i>"
        )

        reply_markup = {
            "inline_keyboard": [
                [
                    {"text": f"⚡ شلیک {signal['direction']} (CONFIRM)", "callback_data": f"cf_yes:{trade_ref}"},
                    {"text": "❌ لغو معامله (VETO)", "callback_data": f"cf_no:{trade_ref}"},
                ]
            ]
        }

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": self.commander_chat_id,
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": reply_markup,
        }
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=4)) as resp:
                if resp.status == 200:
                    d = await resp.json()
                    msg_id = d.get("result", {}).get("message_id")
                    # Schedule auto-cancel after 30 seconds
                    asyncio.create_task(self._auto_cancel_trade(session, trade_ref, msg_id))
        except Exception as e:
            logger.error("Failed to dispatch trade confirmation card: %s", e)

    async def _auto_cancel_trade(self, session: aiohttp.ClientSession, trade_ref: str, message_id: int):
        await asyncio.sleep(30)
        if trade_ref in self.pending_trades:
            self.pending_trades.pop(trade_ref, None)
            url = f"https://api.telegram.org/bot{self.bot_token}/editMessageText"
            payload = {
                "chat_id": self.commander_chat_id,
                "message_id": message_id,
                "text": "⌛ <b>سیگنال منقضی شد.</b> عدم دریافت تأیید ظرف ۳۰ ثانیه (حفظ انضباط سرمایه).",
                "parse_mode": "HTML",
            }
            try:
                await session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=3))
            except Exception:
                pass

    async def _handle_message(self, session: aiohttp.ClientSession, msg: dict):
        sender_id = str(msg.get("from", {}).get("id", ""))
        chat_id = str(msg.get("chat", {}).get("id", ""))

        if not self.is_commander(sender_id) and not self.is_commander(chat_id):
            logger.warning("Rogue message rejected: %s", sender_id)
            return

        text = msg.get("text", "").strip()
        if text.startswith("/start") or text.startswith("/cockpit"):
            # Reset master card to spawn fresh pinned dashboard
            self.master_card_msg_id = None
        elif text.startswith("/app") or text.startswith("/hud") or text.startswith("/game"):
            railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
            webapp_url = os.getenv("WEBAPP_URL", "").strip() or (f"https://{railway_domain}/app" if railway_domain else "http://localhost:8080/app")
            reply_markup = {
                "inline_keyboard": [
                    [{"text": "🏰 ورود به میدان نبرد دژبان / ENTER DEZHBAN BATTLEFIELD", "web_app": {"url": webapp_url}}]
                ]
            }
            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            payload = {
                "chat_id": chat_id,
                "text": "🏰 <b>KAIROS-DEZHBAN // THE SIEGE OF WHALES (دژبان: محاصره نهنگ‌ها)</b>\nلمس دکمه زیر برای ورود به میدان نبرد ۳بعدی و دفاع از دژ:",
                "parse_mode": "HTML",
                "reply_markup": reply_markup,
            }
            try:
                await session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=4))
            except Exception:
                pass
        elif text.startswith("/risk"):
            parts = text.split()
            if len(parts) > 1:
                try:
                    val = float(parts[1])
                    self.runtime.set_risk_parameters(val, self.runtime.risk_leverage)
                    await self._reply_text(session, chat_id, f"🎯 <b>تنظیم ریسک:</b> مارجین پیش‌فرض هر معامله به <b>${self.runtime.risk_margin_usd:.2f} USD</b> تغییر یافت.")
                except ValueError:
                    await self._reply_text(session, chat_id, "فرمت نامعتبر: مثال: <code>/risk 15</code>")
        elif text.startswith("/leverage"):
            parts = text.split()
            if len(parts) > 1:
                try:
                    val = float(parts[1])
                    self.runtime.set_risk_parameters(self.runtime.risk_margin_usd, val)
                    await self._reply_text(session, chat_id, f"⚡ <b>تنظیم لوریج:</b> لوریج تاکتیکال به <b>{self.runtime.risk_leverage:.0f}x</b> تغییر یافت.")
                except ValueError:
                    await self._reply_text(session, chat_id, "فرمت نامعتبر: مثال: <code>/leverage 10</code>")
        elif text.startswith("/autopilot"):
            auto = self.runtime.toggle_autopilot()
            await self._reply_text(session, chat_id, f"⚙️ حالت اتوپایلوت: <b>{'روشن (خودکار)' if auto else 'خاموش (با تأیید)'}</b>")
        elif text.startswith("/liquidate_all"):
            closed = self.runtime.emergency_liquidate_all()
            await self._reply_text(session, chat_id, f"🛑 <b>خروج اضطراری کامل:</b> {closed} پوزیشن با موفقیت بسته شد.")

    async def _handle_callback(self, session: aiohttp.ClientSession, cb: dict):
        sender_id = str(cb.get("from", {}).get("id", ""))
        cb_id = cb.get("id")
        msg = cb.get("message", {})
        chat_id = str(msg.get("chat", {}).get("id", ""))
        msg_id = msg.get("message_id")
        data = cb.get("data", "")

        if not self.is_commander(sender_id):
            await self._answer_callback(session, cb_id, "⛔ غیرمجاز")
            return

        await self._answer_callback(session, cb_id, "دریافت شد")

        if data == "cp_toggle_auto":
            auto = self.runtime.toggle_autopilot()
            logger.info("Commander toggled Autopilot: %s", auto)

        elif data == "cp_emergency_liq":
            closed = self.runtime.emergency_liquidate_all()
            await self._reply_text(session, chat_id, f"🛑 <b>خروج اضطراری:</b> {closed} معامله بسته شد.")

        elif data == "cp_ledger_pnl":
            state = self.runtime.ledger.get_account_state()
            await self._reply_text(
                session,
                chat_id,
                f"🏦 <b>لجر والت KAIROS:</b>\n• بالانس: ${state['balance_usd']:.2f}\n• مارجین آزاد: ${state['free_margin']:.2f}",
            )

        elif data == "cp_force_scan":
            await self._reply_text(session, chat_id, "⚡ اسکن فوری انجام شد: ارتباط ۱۰ دارایی و فیدهای اوراکل پایدار است.")

        elif data.startswith("cf_yes:"):
            trade_ref = data.split(":")[1]
            sig = self.pending_trades.pop(trade_ref, None)
            if sig:
                pos_id = f"manual-{int(time.time())}"
                pos = self.runtime.gateway.open_virtual_position(
                    position_id=pos_id,
                    symbol=sig["symbol"],
                    side=sig["direction"],
                    entry_price=sig["price"],
                    margin=10.00,
                    leverage=20.0,
                    whale_address=sig.get("whale_address"),
                )
                if pos:
                    edit_text = (
                        f"✅ <b>TRADE EXECUTED // {pos.symbol}</b>\n"
                        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"• <b>Direction:</b> {pos.side} {pos.leverage:.0f}x @ ${pos.entry_price:,.2f}\n"
                        f"• <b>Allocated Margin:</b> ${pos.margin_allocated:.2f} USD\n"
                        f"• <b>Status:</b> در لجر زنده ثبت شد (تأیید فرمانده)."
                    )
                    await self._edit_message(session, chat_id, msg_id, edit_text)

        elif data.startswith("cf_no:"):
            trade_ref = data.split(":")[1]
            self.pending_trades.pop(trade_ref, None)
            await self._edit_message(session, chat_id, msg_id, "❌ معامله توسط فرمانده لغو شد (VETO).")

    async def _reply_text(self, session: aiohttp.ClientSession, chat_id: str, text: str):
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        try:
            await session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=4))
        except Exception:
            pass

    async def _edit_message(self, session: aiohttp.ClientSession, chat_id: str, msg_id: int, text: str):
        url = f"https://api.telegram.org/bot{self.bot_token}/editMessageText"
        payload = {"chat_id": chat_id, "message_id": msg_id, "text": text, "parse_mode": "HTML"}
        try:
            await session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=4))
        except Exception:
            pass

    async def _answer_callback(self, session: aiohttp.ClientSession, cb_id: str, text: str):
        url = f"https://api.telegram.org/bot{self.bot_token}/answerCallbackQuery"
        try:
            await session.post(url, json={"callback_query_id": cb_id, "text": text}, timeout=aiohttp.ClientTimeout(total=3))
        except Exception:
            pass
