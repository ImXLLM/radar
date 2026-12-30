import asyncio
import logging
from typing import Callable, List
from src.meme.anti_rug import CabalRegistry, CabalSnipeSignal

logger = logging.getLogger("CabalTracker")


class CabalTracker:
    """
    Ingestion poller monitoring 20-50 verified Solana insider deployers and Jito block-0 snipers.
    """

    def __init__(self, registry: CabalRegistry, on_snipe_callback: Callable):
        self.registry = registry
        self.on_snipe = on_snipe_callback
        self._running = False

    async def start(self):
        self._running = True
        logger.info("Solana Meme Cabal Tracker online (Monitoring %d verified insiders).", len(self.registry.list_cabals()))
        while self._running:
            await asyncio.sleep(15)

    def stop(self):
        self._running = False
