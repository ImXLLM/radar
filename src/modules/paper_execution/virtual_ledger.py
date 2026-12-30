import os
import sqlite3
import time
from typing import Dict, Any, Optional

DEFAULT_VAULT_DB = os.getenv("KAIROS_VAULT_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "kairos_vault.db"))


class VirtualMarginLedger:
    """
    Decoupled Virtual Margin Ledger for KAIROS-SOLO.
    Initializes Commander account with $100.00 USD.
    Persisted in SQLite with WAL mode & atomic mutations.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_VAULT_DB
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
                CREATE TABLE IF NOT EXISTS commander_account (
                    id INTEGER PRIMARY KEY,
                    balance_usd REAL NOT NULL,
                    used_margin REAL NOT NULL,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            cur.execute("SELECT COUNT(*) FROM commander_account WHERE id = 1")
            if cur.fetchone()[0] == 0:
                now = int(time.time())
                cur.execute(
                    """
                    INSERT INTO commander_account (id, balance_usd, used_margin, created_at, updated_at)
                    VALUES (1, 100.00, 0.0, ?, ?)
                    """,
                    (now, now),
                )
            conn.commit()

    def get_account_state(self, unrealized_pnl: float = 0.0) -> Dict[str, float]:
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT balance_usd, used_margin FROM commander_account WHERE id = 1")
            row = cur.fetchone()
            balance = row["balance_usd"]
            used_margin = row["used_margin"]

        equity = balance + unrealized_pnl
        free_margin = max(0.0, equity - used_margin)

        return {
            "balance_usd": round(balance, 2),
            "equity_usd": round(equity, 2),
            "used_margin": round(used_margin, 2),
            "free_margin": round(free_margin, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
        }

    def allocate_margin(self, amount: float) -> bool:
        """Locks margin for an opened position if free margin suffices."""
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT balance_usd, used_margin FROM commander_account WHERE id = 1")
            row = cur.fetchone()
            balance = row["balance_usd"]
            used = row["used_margin"]
            if (balance - used) < amount:
                return False

            now = int(time.time())
            cur.execute(
                """
                UPDATE commander_account
                SET used_margin = used_margin + ?, updated_at = ?
                WHERE id = 1
                """,
                (amount, now),
            )
            conn.commit()
            return True

    def release_margin_and_settle(self, allocated_margin: float, realized_pnl: float):
        """Releases margin and settles realized PnL directly into wallet balance."""
        with self._get_conn() as conn:
            cur = conn.cursor()
            now = int(time.time())
            cur.execute(
                """
                UPDATE commander_account
                SET balance_usd = MAX(0.0, balance_usd + ?),
                    used_margin = MAX(0.0, used_margin - ?),
                    updated_at = ?
                WHERE id = 1
                """,
                (realized_pnl, allocated_margin, now),
            )
            conn.commit()
