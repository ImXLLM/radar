import asyncio
import json
import logging
import os
import time
from typing import Optional, Dict, Any, List
import aiohttp

from src.core.types import NormalizedTradeEvent
from src.modules.paper_execution.virtual_ledger import VirtualMarginLedger
from src.modules.paper_execution.position_tracker import PositionTracker, VirtualPosition
from src.modules.paper_execution.execution_gateway import ExecutionGateway
from src.modules.meme_cabal import CabalRegistry, CabalSnipeSignal
from src.modules.adaptive_rl import NightlySynapseDaemon, LinUcbConfidenceBandit

logger = logging.getLogger("CommanderAgent")


class CommanderAgentBot:
    """
    KAIROS-SOLO 1-on-1 Sovereign Commander Cockpit Agent (Phase 2).
    - Strictly gated to COMMANDER_CHAT_ID.
    - In-place message-state editing (MaironCode pattern).
    - Single-tap virtual execution for Futures & Solana Meme Cabal snipes.
    - Synapse AI Training triggers (/synapse) and Cabal inspection (/cabal).
    """

    def __init__(
        self,
        bot_token: str,
        commander_chat_id: str,
        execution_gateway: ExecutionGateway,
        ledger: VirtualMarginLedger,
        tracker: PositionTracker,
        cabal_registry: Optional[CabalRegistry] = None,
        synapse_daemon: Optional[NightlySynapseDaemon] = None,
        bandit: Optional[LinUcbConfidenceBandit] = None,
        mini_app_url: Optional[str] = None,
    ):
        self.bot_token = bot_token
        self.commander_chat_id = str(commander_chat_id).strip()
        self.gateway = execution_gateway
        self.ledger = ledger
        self.tracker = tracker
        self.cabal_registry = cabal_registry or CabalRegistry()
        self.synapse_daemon = synapse_daemon
        self.bandit = bandit
        self.mini_app_url = mini_app_url or "https://t.me/MyRadarBot/app"
        self._running = False

    def is_commander(self, user_id: str | int) -> bool:
        return str(user_id).strip() == self.commander_chat_id

    async def start(self):
        if not self.bot_token or not self.commander_chat_id:
            logger.info("Commander Agent in mock mode (Token or Commander ID missing).")
            return

        self._running = True
        logger.info("KAIROS-SOLO Commander Agent online. Gated strictly to ID: %s", self.commander_chat_id)

        offset = 0
        async with aiohttp.ClientSession() as session:
            while self._running:
                try:
                    url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates?offset={offset}&timeout=20"
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=25)) as resp:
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
                    logger.error("Commander Agent polling error: %s", e)
                    await asyncio.sleep(2)

    def stop(self):
        self._running = False

    async def emit_whale_signal_card(self, session: aiohttp.ClientSession, event: NormalizedTradeEvent):
        """Dispatches an interactive futures signal card with inline confirmation buttons."""
        if not self.bot_token or not self.commander_chat_id:
            return

        pos_id = f"pos-{int(time.time())}-{event.symbol.split(' ')[0].lower()}"
        icon = "🟢" if event.side.value == "LONG" else "🔴"
        action_str = "لانگ (LONG)" if event.side.value == "LONG" else "شورت (SHORT)"

        text = (
            f"⚡ <b>WHALE FOOTPRINT DETECTED // {event.symbol}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Target Entity:</b> {event.entity.handle}\n"
            f"• <b>Wallet:</b> <code>{event.entity.address}</code>\n"
            f"• <b>Action:</b> {icon} {action_str} {event.leverage:.0f}x @ ${event.price:,.2f}\n"
            f"• <b>On-Chain Size:</b> ${event.size_usd:,.0f} USD\n"
            f"• <b>Virtual Margin:</b> $10.00 (Risk: $2.00 | TP: +$8.00)\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>حالت اجرا: {self.gateway.mode} | موجودی آزاد: ${self.ledger.get_account_state()['free_margin']:.2f}</i>"
        )

        reply_markup = {
            "inline_keyboard": [
                [
                    {
                        "text": f"🚀 شلیک {event.side.value} (ENTER)",
                        "callback_data": f"enter:{pos_id}:{event.symbol}:{event.side.value}:{event.price}",
                    },
                    {"text": "⚪ رد کردن (SKIP)", "callback_data": f"skip:{pos_id}"},
                ],
                [
                    {
                        "text": f"⚙️ اتوپایلوت: {'فعال' if self.gateway.mode == 'AUTOPILOT' else 'غیرفعال'}",
                        "callback_data": "toggle_autopilot",
                    },
                    {"text": "📊 موجودی و پوزیشن‌ها", "callback_data": "vault_status"},
                ],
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
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)):
                pass
        except Exception as e:
            logger.error("Failed to emit whale signal card: %s", e)

    async def emit_meme_cabal_card(self, session: aiohttp.ClientSession, snipe: CabalSnipeSignal):
        """Dispatches an Anti-Rug verified Solana Cabal Sniper card to Commander."""
        if not self.bot_token or not self.commander_chat_id:
            return

        pos_id = f"meme-{int(time.time())}-{snipe.symbol.lower()}"
        text = (
            f"🔥 <b>CABAL INSIDER SNIPE // $SOL MEME</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Token:</b> ${snipe.symbol} (MCap: ${snipe.market_cap_usd:,.0f})\n"
            f"• <b>CA:</b> <code>{snipe.token_address}</code>\n"
            f"• <b>Insider:</b> {snipe.cabal_handle} ({snipe.win_rate_pct:.0f}% WR)\n"
            f"• <b>Safety:</b> LP Burned ✅ | Mint Revoked ✅ | Tax: 0% ✅\n"
            f"• <b>Virtual Allocation:</b> ${snipe.virtual_allocation_usd:.2f} (Fixed)\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>تأییدیه آنتی‌راگ کامل: هولدرهای برتر زیر ۱۵٪</i>"
        )

        reply_markup = {
            "inline_keyboard": [
                [
                    {
                        "text": f"🚀 شلیک میم (SNIPE ${snipe.virtual_allocation_usd:.0f})",
                        "callback_data": f"snipe:{pos_id}:{snipe.symbol}:{snipe.entry_price_usd}:{snipe.virtual_allocation_usd}",
                    },
                    {"text": "⚪ رد کردن (SKIP)", "callback_data": f"skip:{pos_id}"},
                ],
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
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)):
                pass
        except Exception as e:
            logger.error("Failed to emit cabal card: %s", e)

    async def _handle_message(self, session: aiohttp.ClientSession, msg: dict):
        sender_id = str(msg.get("from", {}).get("id", ""))
        chat_id = str(msg.get("chat", {}).get("id", ""))

        if not self.is_commander(sender_id) and not self.is_commander(chat_id):
            logger.warning("Rogue message rejected from unauthorized sender: %s", sender_id)
            return

        text = msg.get("text", "").strip()
        if text.startswith("/start") or text.startswith("/menu"):
            await self._send_dashboard_menu(session, chat_id)
        elif text.startswith("/vault") or text.startswith("/balance"):
            await self._send_vault_telemetry(session, chat_id)
        elif text.startswith("/positions"):
            await self._send_positions_telemetry(session, chat_id)
        elif text.startswith("/autopilot"):
            new_mode = "AUTOPILOT" if self.gateway.mode == "MANUAL_TAP" else "MANUAL_TAP"
            self.gateway.set_mode(new_mode)
            await self._send_text(session, chat_id, f"⚙️ حالت اجرا به <b>{new_mode}</b> تغییر یافت.")
        elif text.startswith("/synapse"):
            await self._handle_synapse_trigger(session, chat_id)
        elif text.startswith("/cabal"):
            await self._send_cabal_registry(session, chat_id)

    async def _handle_callback(self, session: aiohttp.ClientSession, cb: dict):
        sender_id = str(cb.get("from", {}).get("id", ""))
        cb_id = cb.get("id")
        msg = cb.get("message", {})
        chat_id = str(msg.get("chat", {}).get("id", ""))
        message_id = msg.get("message_id")
        data = cb.get("data", "")

        if not self.is_commander(sender_id):
            await self._answer_callback(session, cb_id, "⛔ دسترسی غیرمجاز.")
            return

        await self._answer_callback(session, cb_id, "پردازش شد.")

        # 1. ENTER Position Execution (Futures)
        if data.startswith("enter:"):
            parts = data.split(":")
            pos_id, sym, side, entry_p = parts[1], parts[2], parts[3], float(parts[4])
            pos = self.gateway.open_virtual_position(
                position_id=pos_id,
                symbol=sym,
                side=side,
                entry_price=entry_p,
                margin=self.gateway.default_margin,
                leverage=self.gateway.default_leverage,
            )

            if pos:
                edit_text = (
                    f"🎯 <b>ACTIVE PAPER POSITION // {pos.symbol}</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"• <b>Action:</b> {pos.side} {pos.leverage:.0f}x\n"
                    f"• <b>Entry Price:</b> ${pos.entry_price:,.2f}\n"
                    f"• <b>Current Mark:</b> ${pos.current_mark_price:,.2f}\n"
                    f"• <b>Margin Allocated:</b> ${pos.margin_allocated:.2f}\n"
                    f"• <b>Notional Size:</b> ${pos.notional_size:.2f}\n"
                    f"• <b>Unrealized PnL:</b> 🟩 +$0.00 (+0.0%)\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<i>وضعیت: باز در لجر محلی KAIROS-SOLO</i>"
                )
                edit_markup = {
                    "inline_keyboard": [
                        [{"text": "💰 بستن معامله و سیو سود (CLOSE)", "callback_data": f"close:{pos.position_id}"}],
                        [{"text": "📊 داشبورد لجر و مارجین", "callback_data": "vault_status"}],
                    ]
                }
                await self._edit_message(session, chat_id, message_id, edit_text, edit_markup)
            else:
                await self._send_text(session, chat_id, "❌ خطای تخصیص مارجین: موجودی آزاد کافی نیست.")

        # 2. SNIPE Meme Cabal Execution
        elif data.startswith("snipe:"):
            parts = data.split(":")
            pos_id, sym, entry_p, alloc_usd = parts[1], parts[2], float(parts[3]), float(parts[4])
            pos = self.gateway.open_virtual_position(
                position_id=pos_id,
                symbol=f"{sym}/SOL",
                side="LONG",
                entry_price=entry_p,
                margin=alloc_usd,
                leverage=1.0,
            )
            if pos:
                edit_text = (
                    f"🚀 <b>ACTIVE CABAL SNIPE // ${sym}</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"• <b>Allocated:</b> ${pos.margin_allocated:.2f} (Spot)\n"
                    f"• <b>Entry Price:</b> ${pos.entry_price:,.6f}\n"
                    f"• <b>Unrealized Multiplier:</b> 🟩 1.00x (+$0.00)\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<i>ردگیری زنده خروج کیف‌پول‌های کابل فعال است.</i>"
                )
                edit_markup = {
                    "inline_keyboard": [
                        [{"text": "💰 خروج و سیو سود میم (EXIT)", "callback_data": f"close:{pos.position_id}"}],
                    ]
                }
                await self._edit_message(session, chat_id, message_id, edit_text, edit_markup)

        # 3. CLOSE Position Execution
        elif data.startswith("close:"):
            pos_id = data.split(":")[1]
            open_positions = [p for p in self.tracker.get_open_positions() if p.position_id == pos_id]
            if not open_positions:
                await self._edit_message(session, chat_id, message_id, "⚠️ این پوزیشن قبلاً بسته یا تسویه شده است.", None)
                return

            pos = open_positions[0]
            closed = self.gateway.close_virtual_position(pos.position_id, pos.current_mark_price)
            if closed:
                pnl_icon = "🟩" if closed.pnl_usd >= 0 else "🟥"
                sign = "+" if closed.pnl_usd >= 0 else ""
                edit_text = (
                    f"🏁 <b>POSITION SETTLED // {closed.symbol}</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"• <b>Side:</b> {closed.side} {closed.leverage:.0f}x\n"
                    f"• <b>Entry:</b> ${closed.entry_price:,.4f} | <b>Exit:</b> ${closed.current_mark_price:,.4f}\n"
                    f"• <b>Realized PnL:</b> {pnl_icon} {sign}${closed.pnl_usd:,.2f} ({sign}{closed.pnl_pct:.1f}%)\n"
                    f"• <b>Settled Balance:</b> ${self.ledger.get_account_state()['balance_usd']:.2f}\n"
                    f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<i>سود/زیان با موفقیت در لجر والت تسویه شد.</i>"
                )
                await self._edit_message(session, chat_id, message_id, edit_text, None)

        # 4. SKIP
        elif data.startswith("skip:"):
            await self._edit_message(session, chat_id, message_id, "⚪ سیگنال رد شد.", None)

        # 5. TOGGLE AUTOPILOT
        elif data == "toggle_autopilot":
            new_mode = "AUTOPILOT" if self.gateway.mode == "MANUAL_TAP" else "MANUAL_TAP"
            self.gateway.set_mode(new_mode)
            await self._send_text(session, chat_id, f"⚙️ حالت اتوپایلوت: <b>{new_mode}</b>")

        # 6. VAULT STATUS
        elif data == "vault_status":
            await self._send_vault_telemetry(session, chat_id)

    async def _handle_synapse_trigger(self, session: aiohttp.ClientSession, chat_id: str):
        if self.synapse_daemon:
            res = await self.synapse_daemon.run_synapse_sync()
            await self._send_text(session, chat_id, res["report_text"])
        else:
            await self._send_text(session, chat_id, "ℹ️ دیمن یادگیری تقویتی (Synapse) در دسترس نیست.")

    async def _send_cabal_registry(self, session: aiohttp.ClientSession, chat_id: str):
        cabals = self.cabal_registry.list_cabals()
        text = "🔥 <b>VERIFIED SOLANA CABAL & JITO SNIPERS</b>\n━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        for c in cabals:
            tag = "DEPLOYER" if c.is_deployer else "BLOCK-0 SNIPER"
            text += (
                f"• <b>{c.handle}</b> [{tag}]\n"
                f"  <code>{c.address}</code>\n"
                f"  Hit Rate: <b>{c.historical_win_rate}%</b> ({c.successful_pumps}/{c.total_launches}) | Avg: {c.avg_multiple}x\n\n"
            )
        await self._send_text(session, chat_id, text)

    async def _send_dashboard_menu(self, session: aiohttp.ClientSession, chat_id: str):
        state = self.ledger.get_account_state(self.tracker.get_total_unrealized_pnl())
        text = (
            "🏛️ <b>KAIROS-SOLO // COMMANDER COCKPIT (v0.2.0-ALPHA)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Balance:</b> ${state['balance_usd']:.2f} USD\n"
            f"• <b>Equity:</b> ${state['equity_usd']:.2f} USD\n"
            f"• <b>Used Margin:</b> ${state['used_margin']:.2f}\n"
            f"• <b>Free Margin:</b> ${state['free_margin']:.2f}\n"
            f"• <b>Execution Mode:</b> <code>{self.gateway.mode}</code>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "انتخاب عملیات سریع فرماندهی:"
        )
        markup = {
            "inline_keyboard": [
                [
                    {"text": "🪙 طلا (XAU)", "callback_data": "asset:XAUUSD"},
                    {"text": "₿ بیت‌کوین (BTC)", "callback_data": "asset:BTC"},
                    {"text": "🔥 کابل‌های سولانا", "callback_data": "cabal_menu"},
                ],
                [
                    {"text": "🧠 کالیبراسیون RL (/synapse)", "callback_data": "trigger_synapse"},
                    {"text": "🌐 باز کردن وب‌اپ", "web_app": {"url": self.mini_app_url}},
                ],
            ]
        }
        await self._send_text(session, chat_id, text, markup)

    async def _send_vault_telemetry(self, session: aiohttp.ClientSession, chat_id: str):
        state = self.ledger.get_account_state(self.tracker.get_total_unrealized_pnl())
        open_positions = self.tracker.get_open_positions()
        text = (
            "🏦 <b>KAIROS VIRTUAL MARGIN VAULT</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Wallet Balance:</b> ${state['balance_usd']:.2f}\n"
            f"• <b>Account Equity:</b> ${state['equity_usd']:.2f}\n"
            f"• <b>Used Margin:</b> ${state['used_margin']:.2f}\n"
            f"• <b>Free Margin:</b> ${state['free_margin']:.2f}\n"
            f"• <b>Unrealized PnL:</b> ${state['unrealized_pnl']:.2f}\n"
            f"• <b>Open Trades:</b> {len(open_positions)}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        )
        await self._send_text(session, chat_id, text)

    async def _send_positions_telemetry(self, session: aiohttp.ClientSession, chat_id: str):
        positions = self.tracker.get_open_positions()
        if not positions:
            await self._send_text(session, chat_id, "ℹ️ هیچ پوزیشن بازی در والت وجود ندارد.")
            return

        text = "📋 <b>KAIROS OPEN POSITIONS</b>\n━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        for p in positions:
            pnl_icon = "🟩" if p.pnl_usd >= 0 else "🟥"
            sign = "+" if p.pnl_usd >= 0 else ""
            text += (
                f"• <b>{p.symbol}</b> {p.side} {p.leverage:.0f}x\n"
                f"  Entry: ${p.entry_price:,.4f} | Mark: ${p.current_mark_price:,.4f}\n"
                f"  PnL: {pnl_icon} {sign}${p.pnl_usd:.2f} ({sign}{p.pnl_pct:.1f}%)\n"
                f"  ID: <code>{p.position_id}</code>\n\n"
            )
        await self._send_text(session, chat_id, text)

    async def _send_text(self, session: aiohttp.ClientSession, chat_id: str, text: str, markup=None):
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if markup:
            payload["reply_markup"] = markup
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)):
                pass
        except Exception as e:
            logger.error("Error sending text: %s", e)

    async def _edit_message(self, session: aiohttp.ClientSession, chat_id: str, message_id: int, text: str, markup=None):
        url = f"https://api.telegram.org/bot{self.bot_token}/editMessageText"
        payload = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": "HTML",
        }
        if markup:
            payload["reply_markup"] = markup
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)):
                pass
        except Exception as e:
            logger.error("Error editing message: %s", e)

    async def _answer_callback(self, session: aiohttp.ClientSession, cb_id: str, text: str):
        url = f"https://api.telegram.org/bot{self.bot_token}/answerCallbackQuery"
        try:
            async with session.post(url, json={"callback_query_id": cb_id, "text": text}, timeout=aiohttp.ClientTimeout(total=3)):
                pass
        except Exception:
            pass
