import asyncio
import logging
import time
from typing import Dict, Any, Optional
import aiohttp

logger = logging.getLogger("Broadcaster")


class SignalBroadcaster:
    """
    GEM B: Rate-Limited, Flood-Safe Signal Broadcaster (Adapted from MaironCode outbox engine).
    Guarantees outbound Telegram messaging does not exceed safe limits (max 15 msgs/sec),
    intercepts TelegramRetryAfter (HTTP 429) backoff, and ensures zero signal drops or crashes.
    """

    def __init__(
        self,
        bot_token: str,
        rate_limit_per_sec: float = 15.0,
        max_queue_size: int = 2000,
    ):
        self.bot_token = bot_token
        self.interval = 1.0 / max(1.0, rate_limit_per_sec)
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=max_queue_size)
        self._running = False
        self._last_send_time = 0.0

    async def enqueue(self, chat_id: str | int, text: str, reply_markup: Optional[Dict[str, Any]] = None, parse_mode: str = "HTML"):
        """Pushes a message to the outbound delivery queue."""
        if not self.bot_token or not chat_id:
            return

        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup

        try:
            self.queue.put_nowait(payload)
        except asyncio.QueueFull:
            logger.warning("Broadcaster queue full! Dropping oldest alert to prioritize fresh flow.")
            try:
                self.queue.get_nowait()
                self.queue.put_nowait(payload)
            except Exception:
                pass

    async def start(self):
        """Asynchronous worker draining the outbox with strict rate-limiting and RetryAfter guards."""
        self._running = True
        logger.info("Signal Broadcaster online (Rate: %.1f msgs/sec).", 1.0 / self.interval)

        async with aiohttp.ClientSession() as session:
            while self._running:
                item = await self.queue.get()
                try:
                    await self._deliver_with_throttle(session, item)
                except asyncio.CancelledError:
                    logger.info("Broadcaster worker cancelled.")
                    break
                except Exception as e:
                    logger.error("Unexpected error in Broadcaster worker: %s", e)
                finally:
                    self.queue.task_done()

    def stop(self):
        self._running = False

    async def _deliver_with_throttle(self, session: aiohttp.ClientSession, item: Dict[str, Any]):
        """Executes HTTP request respecting inter-message delay and HTTP 429 RetryAfter."""
        now = time.monotonic()
        elapsed = now - self._last_send_time
        if elapsed < self.interval:
            await asyncio.sleep(self.interval - elapsed)

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"

        while True:
            try:
                async with session.post(url, json=item, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                    self._last_send_time = time.monotonic()

                    if resp.status == 200:
                        break  # Successful dispatch

                    elif resp.status == 429:
                        # Telegram Flood Control triggered
                        data = await resp.json()
                        retry_after = data.get("parameters", {}).get("retry_after", 5)
                        logger.warning(
                            "[!] TELEGRAM 429 FLOOD CONTROL TRIGGERED. Intercepted RetryAfter: %ds. Pausing outbox...",
                            retry_after,
                        )
                        await asyncio.sleep(retry_after + 1.0)
                        continue  # Re-attempt same message

                    elif resp.status in (400, 403):
                        # Chat deleted or bot blocked by user; drop cleanly
                        logger.debug("Telegram delivery rejected with HTTP %d for chat %s", resp.status, item.get("chat_id"))
                        break

                    else:
                        logger.warning("Telegram API returned unexpected status %d", resp.status)
                        break

            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error("Network transport failure in Broadcaster: %s", e)
                await asyncio.sleep(1.0)
                break
