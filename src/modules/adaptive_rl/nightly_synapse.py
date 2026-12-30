import asyncio
import logging
from typing import Dict, Any, Optional
import aiohttp

from src.modules.adaptive_rl.experience_buffer import ExperienceBuffer
from src.modules.adaptive_rl.linucb_bandit import LinUcbConfidenceBandit

logger = logging.getLogger("NightlySynapse")


class NightlySynapseDaemon:
    """
    Nightly Synapse Optimization Daemon.
    Aggregates completed paper trade transitions, updates LinUCB Bayesian confidence matrices,
    and dispatches an executive intelligence report to the Commander.
    """

    def __init__(
        self,
        experience_buffer: ExperienceBuffer,
        bandit: LinUcbConfidenceBandit,
        bot_token: Optional[str] = None,
        commander_chat_id: Optional[str] = None,
        sync_interval_seconds: int = 86400,  # 24 hours
    ):
        self.buffer = experience_buffer
        self.bandit = bandit
        self.bot_token = bot_token
        self.commander_chat_id = commander_chat_id
        self.sync_interval = sync_interval_seconds
        self._running = False

    async def start(self):
        self._running = True
        logger.info("Nightly Synapse Daemon online (Interval: %ds).", self.sync_interval)
        while self._running:
            try:
                await asyncio.sleep(self.sync_interval)
                await self.run_synapse_sync()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in Nightly Synapse worker: %s", e)

    def stop(self):
        self._running = False

    async def run_synapse_sync(self) -> Dict[str, Any]:
        """Executes a training & weight calibration pass across recorded transitions."""
        transitions = self.buffer.fetch_recent_transitions(limit=100)
        stats = self.buffer.get_aggregate_stats()

        top_performer = "N/A"
        degraded = "N/A"

        for t in transitions:
            self.bandit.update_weight(t["entity_address"], t["reward"], t["pnl"])

        top_entities = self.bandit.get_top_weighted_entities()
        if top_entities:
            top_addr, top_w = next(iter(top_entities.items()))
            top_performer = f"{top_addr[:8]}... (w={top_w})"
            least_addr, least_w = next(iter(reversed(list(top_entities.items()))))
            degraded = f"{least_addr[:8]}... (w={least_w})"

        report = (
            "🧠 <b>KAIROS SYNAPSE REPORT // REINFORCEMENT UPDATE</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Total Transitions:</b> {stats['total_transitions']}\n"
            f"• <b>Net Realized Reward:</b> {stats['total_reward']:+.2f}\n"
            f"• <b>Average Reward / Trade:</b> {stats['avg_reward']:+.3f}\n"
            f"• <b>Top Alpha Entity:</b> <code>{top_performer}</code>\n"
            f"• <b>Decayed Counterparty:</b> <code>{degraded}</code>\n"
            f"• <b>Policy Stance:</b> <code>ADAPTIVE FADE ON CRITICAL LIQUIDATIONS</code>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "<i>Bayesian Confidence Matrices Calibrated Successfully.</i>"
        )

        if self.bot_token and self.commander_chat_id:
            async with aiohttp.ClientSession() as session:
                url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
                payload = {
                    "chat_id": self.commander_chat_id,
                    "text": report,
                    "parse_mode": "HTML",
                }
                try:
                    async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5)):
                        pass
                except Exception as e:
                    logger.warning("Failed to dispatch synapse report to Commander: %s", e)

        return {
            "stats": stats,
            "top_performer": top_performer,
            "degraded": degraded,
            "report_text": report,
        }
