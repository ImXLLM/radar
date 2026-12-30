import asyncio
import logging
import os
import time
from typing import Dict, Any, Optional
import aiohttp

from src.ledger.vault import VirtualMarginLedger, PositionTracker

logger = logging.getLogger("DailyDossier")


class DailyDossierDispatcher:
    """
    Automated Nightly Dossier Dispatcher.
    Runs daily at 23:59 UTC or on-demand to format a 24-hour summary card
    and dispatches it directly to COMMANDER_CHAT_ID (zero chat spam).
    """

    def __init__(
        self,
        bot_token: str,
        commander_chat_id: str,
        ledger: VirtualMarginLedger,
        tracker: PositionTracker,
    ):
        self.bot_token = bot_token.strip()
        self.commander_chat_id = str(commander_chat_id).strip()
        self.ledger = ledger
        self.tracker = tracker
        self._running = False

    def build_dossier_payload(
        self,
        anti_rug_blocked: int = 0,
        oracle_snipes: int = 0,
        trapped_fades: int = 0,
    ) -> Dict[str, Any]:
        """Calculates 24-hour metrics and generates the telegraphic summary card."""
        unrealized = self.tracker.get_total_unrealized_pnl()
        state = self.ledger.get_account_state(unrealized)
        open_positions = self.tracker.get_open_positions()

        # Net PnL relative to initial $100 baseline
        total_pnl = state["balance_usd"] - 100.00
        roi_pct = (total_pnl / 100.00) * 100.0
        pnl_icon = "🟩" if total_pnl >= 0 else "🟥"
        pnl_sign = "+" if total_pnl >= 0 else ""

        text = (
            "🏛️ <b>KAIROS-SOLO // NIGHTLY EXECUTIVE DOSSIER (23:59 UTC)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>24H Settled Balance:</b> <b>${state['balance_usd']:.2f} USD</b>\n"
            f"• <b>Total Net PnL:</b>       {pnl_icon} <b>{pnl_sign}${total_pnl:.2f} ({pnl_sign}{roi_pct:.1f}%)</b>\n"
            f"• <b>Active Free Margin:</b>  ${state['free_margin']:.2f} USD\n"
            f"• <b>Active Open Trades:</b>  {len(open_positions)}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "<b>🎯 QUANTITATIVE SPECIALIZED METRICS:</b>\n"
            f"• <b>Trapped-Whale FADEs:</b>  {trapped_fades} Seized\n"
            f"• <b>Oracle Latency Snipes:</b> {oracle_snipes} Dislocation Windows\n"
            f"• <b>Catastrophic Rugs Saved:</b> {anti_rug_blocked} Blocked (100% Invariant)\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>Execution Status: 100% Autonomous | Database Backup Teleported Below</i>"
        )
        return {"text": text, "parse_mode": "HTML"}

    def generate_db_backup_bytes(self) -> Optional[bytes]:
        """Creates an atomic vacuum snapshot of the SQLite ledger database."""
        import sqlite3
        import io
        src_path = self.ledger.db_path
        if not os.path.exists(src_path):
            return None

        try:
            # Atomic SQLite backup to memory buffer
            src_conn = sqlite3.connect(src_path)
            dest_conn = sqlite3.connect(":memory:")
            src_conn.backup(dest_conn)
            src_conn.close()

            # Serialize memory db to bytes
            backup_bytes = io.BytesIO()
            for line in dest_conn.iterdump():
                backup_bytes.write(f"{line}\n".encode("utf-8"))
            dest_conn.close()
            return backup_bytes.getvalue()
        except Exception as e:
            logger.error("Failed to generate atomic SQLite backup: %s", e)
            return None

    async def start(self):
        if not self.bot_token or not self.commander_chat_id:
            logger.info("Daily Dossier Dispatcher in mock mode.")
            return

        self._running = True
        logger.info("Daily Dossier Dispatcher online (Scheduled for 23:59 UTC).")

        while self._running:
            try:
                # Sleep in 60s intervals checking for 23:59 UTC
                now_gm = time.gmtime()
                if now_gm.tm_hour == 23 and now_gm.tm_min == 59:
                    await self.dispatch_dossier()
                    await asyncio.sleep(70)  # Avoid double trigger within same minute
                await asyncio.sleep(45)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Dossier worker tick error: %s", e)
                await asyncio.sleep(30)

    def stop(self):
        self._running = False

    async def dispatch_dossier(self, anti_rug_blocked: int = 0, oracle_snipes: int = 0, trapped_fades: int = 0) -> bool:
        if not self.bot_token or not self.commander_chat_id:
            return False

        payload = self.build_dossier_payload(anti_rug_blocked, oracle_snipes, trapped_fades)
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        post_data = {
            "chat_id": self.commander_chat_id,
            "text": payload["text"],
            "parse_mode": payload["parse_mode"],
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=post_data, timeout=aiohttp.ClientTimeout(total=6)) as resp:
                    ok = resp.status == 200

                # 2. Nightly Database Teleport: Send raw SQLite backup document
                db_bytes = self.generate_db_backup_bytes()
                if db_bytes:
                    doc_url = f"https://api.telegram.org/bot{self.bot_token}/sendDocument"
                    form = aiohttp.FormData()
                    form.add_field("chat_id", self.commander_chat_id)
                    form.add_field("caption", f"🗄️ KAIROS-SOLO Daily Database Teleport ({time.strftime('%Y-%m-%d %H:%M UTC')})")
                    form.add_field(
                        "document",
                        db_bytes,
                        filename=f"kairos_vault_{time.strftime('%Y%m%d')}.sql",
                        content_type="application/sql",
                    )
                    async with session.post(doc_url, data=form, timeout=aiohttp.ClientTimeout(total=15)) as doc_resp:
                        if doc_resp.status == 200:
                            logger.info("Nightly SQLite Database Teleport successfully dispatched to Commander.")
                return ok
        except Exception as e:
            logger.error("Failed to dispatch nightly dossier: %s", e)
            return False
