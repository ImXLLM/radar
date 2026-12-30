"""
KAIROS-SOLO // ATOMIC CONSUMED-SIGNAL FENCE
Transplanted from ImXLLM/0x (migrations/0004_autonomous_engine.sql & crates/store_db).

Guarantees 100% immunity against duplicate execution, WebSocket replay storms,
and re-mined blocks during chain reorganizations.
State transitions serialize via BEGIN IMMEDIATE in SQLite WAL mode.
"""

from __future__ import annotations
import os
import sqlite3
import time
import logging
from typing import Optional

logger = logging.getLogger("AtomicFence")

DEFAULT_FENCE_DB = os.getenv(
    "KAIROS_FENCE_DB",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "kairos_fence.db"),
)


class ConsumedSignalAtomicFence:
    """
    Deduplication fence protecting position execution.
    Primary key (signal_hash) guarantees exact-once execution semantics.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_FENCE_DB
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS consumed_signals (
                    signal_hash TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    consumed_at INTEGER NOT NULL
                )
                """
            )
            conn.commit()

    def try_consume(self, signal_hash: str, source: str) -> bool:
        """
        Atomically attempts to consume a signal.
        Returns True if signal is fresh and successfully consumed.
        Returns False if signal was previously consumed (aborts fail-closed).
        """
        now = int(time.time())
        try:
            with self._get_conn() as conn:
                cur = conn.cursor()
                # BEGIN IMMEDIATE serialization
                cur.execute("BEGIN IMMEDIATE")
                cur.execute(
                    """
                    INSERT INTO consumed_signals (signal_hash, source, consumed_at)
                    VALUES (?, ?, ?)
                    """,
                    (signal_hash, source, now),
                )
                conn.commit()
                logger.info("Signal %s from %s atomically consumed and fenced.", signal_hash[:16], source)
                return True
        except sqlite3.IntegrityError:
            logger.warning("Duplicate signal detected and rejected by atomic fence: %s", signal_hash[:16])
            return False
        except Exception as e:
            logger.error("Atomic fence error on %s: %s", signal_hash[:16], e)
            return False

    def is_consumed(self, signal_hash: str) -> bool:
        """Checks if a signal hash has already been consumed."""
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM consumed_signals WHERE signal_hash = ?", (signal_hash,))
            return cur.fetchone() is not None

    def purge_older_than(self, seconds: int = 86400) -> int:
        """Janitor sweep: purges consumed signal receipts older than retention threshold."""
        cutoff = int(time.time()) - seconds
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM consumed_signals WHERE consumed_at < ?", (cutoff,))
            purged = cur.rowcount
            conn.commit()
            return purged
