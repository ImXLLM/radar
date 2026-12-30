import os
import sqlite3
import time
from typing import Optional, Dict, Any

DEFAULT_DB_PATH = os.getenv("SQLITE_DB_PATH", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "radar.db"))


class SubscriptionManager:
    """
    Manages VIP subscriptions and pending invoices in SQLite.
    Optimized for high-concurrency with WAL mode, busy_timeout=10000ms,
    and persistent storage directory handling.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # Enforce WAL mode and busy timeout for high-throughput concurrency
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS subscriptions (
                    user_id INTEGER PRIMARY KEY,
                    tier TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS invoices (
                    invoice_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    tier TEXT NOT NULL,
                    amount_usd REAL NOT NULL,
                    expected_amount REAL NOT NULL,
                    token TEXT NOT NULL,
                    network TEXT NOT NULL,
                    deposit_address TEXT NOT NULL,
                    status TEXT NOT NULL,
                    tx_hash TEXT UNIQUE,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                )
                """
            )
            conn.commit()

    def is_vip(self, user_id: int) -> bool:
        if not user_id:
            return False
        now = int(time.time())
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 1 FROM subscriptions
                WHERE user_id = ? AND status = 'ACTIVE' AND expires_at > ?
                """,
                (user_id, now),
            )
            return cursor.fetchone() is not None

    def grant_vip(self, user_id: int, duration_days: int = 30) -> Dict[str, Any]:
        now = int(time.time())
        expires_at = now + (duration_days * 86400)
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO subscriptions (user_id, tier, status, created_at, expires_at)
                VALUES (?, 'VIP', 'ACTIVE', ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    status = 'ACTIVE',
                    expires_at = MAX(expires_at, ?) + ?
                """,
                (user_id, now, expires_at, now, duration_days * 86400),
            )
            conn.commit()
        return {"user_id": user_id, "tier": "VIP", "status": "ACTIVE", "expires_at": expires_at}

    def revoke_subscription(self, user_id: int) -> bool:
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE subscriptions
                SET status = 'REVOKED'
                WHERE user_id = ?
                """,
                (user_id,),
            )
            conn.commit()
            return cursor.rowcount > 0

    def get_system_stats(self) -> Dict[str, Any]:
        now = int(time.time())
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM subscriptions")
            total_users = cursor.fetchone()[0]

            cursor.execute(
                "SELECT COUNT(*) FROM subscriptions WHERE status = 'ACTIVE' AND expires_at > ?",
                (now,),
            )
            active_vips = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM invoices WHERE status = 'PENDING'")
            pending_invoices = cursor.fetchone()[0]

            cursor.execute("SELECT COALESCE(SUM(expected_amount), 0.0) FROM invoices WHERE status = 'SETTLED'")
            total_usdt_collected = cursor.fetchone()[0]

            return {
                "total_users": total_users,
                "active_vips": active_vips,
                "pending_invoices": pending_invoices,
                "total_usdt_collected": round(total_usdt_collected, 2),
            }
