import asyncio
import logging
import time
from typing import Optional
import aiohttp

from src.core.billing.subscription_manager import SubscriptionManager
from src.core.api import broadcast_market_event

logger = logging.getLogger("SubscriptionSweeper")


class SubscriptionSweeper:
    """
    GEM A: Autonomous VIP Retention & Teardown Sweeper (Adapted from MaironCode retention pattern).
    Periodically checks for expired VIP subscriptions in SQLite, transitions their status,
    notifies the user via Telegram, and emits real-time events to immediately mask alpha feeds.
    """

    def __init__(
        self,
        sub_manager: SubscriptionManager,
        bot_token: str,
        sweep_interval: int = 60,
    ):
        self.sub_manager = sub_manager
        self.bot_token = bot_token
        self.sweep_interval = sweep_interval
        self._running = False

    async def start(self):
        """Main asynchronous sweeper loop."""
        self._running = True
        logger.info("VIP Subscription Sweeper initialized (interval: %ds).", self.sweep_interval)

        async with aiohttp.ClientSession() as session:
            while self._running:
                try:
                    await self._sweep_expired_subscriptions(session)
                except asyncio.CancelledError:
                    logger.info("Subscription Sweeper received cancellation.")
                    break
                except Exception as e:
                    logger.error("Error in Subscription Sweeper execution: %s", e)

                await asyncio.sleep(self.sweep_interval)

    def stop(self):
        self._running = False

    async def _sweep_expired_subscriptions(self, session: aiohttp.ClientSession):
        """Finds expired active subscriptions and tears them down atomically."""
        now = int(time.time())
        expired_users = []

        with self.sub_manager._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT user_id, tier, expires_at
                FROM subscriptions
                WHERE status = 'ACTIVE' AND expires_at <= ?
                """,
                (now,),
            )
            rows = cursor.fetchall()

            for row in rows:
                u_id = row[0]
                cursor.execute(
                    """
                    UPDATE subscriptions
                    SET status = 'EXPIRED'
                    WHERE user_id = ?
                    """,
                    (u_id,),
                )
                expired_users.append(u_id)
            conn.commit()

        if expired_users:
            logger.info("Sweeper transitioned %d expired VIP subscriptions to EXPIRED.", len(expired_users))

            for user_id in expired_users:
                # 1. Send Brutalist Telegram Expiration Alert
                if self.bot_token:
                    await self._send_expiration_notice(session, user_id)

                # 2. Emit WebSocket revocation event to immediately mask live alpha
                await broadcast_market_event(
                    "SUBSCRIPTION_REVOKED",
                    {
                        "user_id": user_id,
                        "status": "EXPIRED",
                        "message": "VIP clearance expired. Feed access reverted to Free Preview.",
                    },
                )

    async def _send_expiration_notice(self, session: aiohttp.ClientSession, user_id: int):
        """Sends a clean, brutalist notification to the expired user."""
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        text = (
            "<b>[!] SECURITY NOTICE // VIP ACCESS TERMINATION</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "Your Smart Money Radar VIP clearance has expired.\n\n"
            "• Precision entry prices, whale wallet handles, and 0-block liquidation alerts have been locked.\n"
            "• Renew anytime via Mini App or type /start to generate an Arbitrum USDT invoice.\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "<i>Status: Reverted to Free Preview Mode</i>"
        )
        payload = {
            "chat_id": user_id,
            "text": text,
            "parse_mode": "HTML",
        }
        try:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    logger.info("Sent VIP expiration alert to user %d.", user_id)
                else:
                    logger.warning("Telegram API returned %d when notifying user %d.", resp.status, user_id)
        except Exception as e:
            logger.warning("Failed to dispatch expiration notice to user %d: %s", user_id, e)
