import os
import sqlite3
import time
from typing import Dict, Any, Optional
from src.ledger.precise_math import PreciseMath, MICRO_SCALE

DEFAULT_VAULT_DB = os.getenv("KAIROS_VAULT_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "kairos_vault.db"))

# Initial Commander Balance: exactly $100.00 in micro-USDT (100_000_000 micro-USDT)
INITIAL_BALANCE_MICRO = 100 * MICRO_SCALE


class VirtualMarginLedger:
    """
    Decoupled Virtual Margin Ledger for KAIROS-SOLO (v1.1.0-SOVEREIGN).
    Transplanted integer precision from ImXLLM/0x (PreciseMath).
    Eliminates IEEE-754 float drift across all balances, allocations, and realized PnL.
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
                    balance_micro INTEGER NOT NULL,
                    used_margin_micro INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            # Check legacy float schema vs micro-integer schema
            cur.execute("PRAGMA table_info(commander_account)")
            columns = {row["name"]: row["type"] for row in cur.fetchall()}
            if "balance_usd" in columns:
                # Migrate legacy float columns to integer micro-USDT
                cur.execute("SELECT balance_usd, used_margin FROM commander_account WHERE id = 1")
                row = cur.fetchone()
                bal_micro = PreciseMath.to_micro(row["balance_usd"]) if row else INITIAL_BALANCE_MICRO
                used_micro = PreciseMath.to_micro(row["used_margin"]) if row else 0
                now = int(time.time())
                cur.execute("DROP TABLE commander_account")
                cur.execute(
                    """
                    CREATE TABLE commander_account (
                        id INTEGER PRIMARY KEY,
                        balance_micro INTEGER NOT NULL,
                        used_margin_micro INTEGER NOT NULL,
                        created_at INTEGER NOT NULL,
                        updated_at INTEGER NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    INSERT INTO commander_account (id, balance_micro, used_margin_micro, created_at, updated_at)
                    VALUES (1, ?, ?, ?, ?)
                    """,
                    (bal_micro, used_micro, now, now),
                )
            else:
                cur.execute("SELECT COUNT(*) FROM commander_account WHERE id = 1")
                if cur.fetchone()[0] == 0:
                    now = int(time.time())
                    cur.execute(
                        """
                        INSERT INTO commander_account (id, balance_micro, used_margin_micro, created_at, updated_at)
                        VALUES (1, ?, 0, ?, ?)
                        """,
                        (INITIAL_BALANCE_MICRO, now, now),
                    )
            conn.commit()

    def get_account_state_micro(self, unrealized_pnl_micro: int = 0) -> Dict[str, int]:
        """Returns exact integer micro-unit ledger state."""
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT balance_micro, used_margin_micro FROM commander_account WHERE id = 1")
            row = cur.fetchone()
            balance = row["balance_micro"]
            used_margin = row["used_margin_micro"]

        equity = balance + unrealized_pnl_micro
        free_margin = max(0, equity - used_margin)

        return {
            "balance_micro": balance,
            "equity_micro": equity,
            "used_margin_micro": used_margin,
            "free_margin_micro": free_margin,
            "unrealized_pnl_micro": unrealized_pnl_micro,
        }

    def get_account_state(self, unrealized_pnl: float = 0.0) -> Dict[str, float]:
        """Backward-compatible float representation for display / telegram cards."""
        unrealized_micro = PreciseMath.to_micro(unrealized_pnl)
        state_micro = self.get_account_state_micro(unrealized_micro)

        return {
            "balance_usd": PreciseMath.from_micro(state_micro["balance_micro"]),
            "equity_usd": PreciseMath.from_micro(state_micro["equity_micro"]),
            "used_margin": PreciseMath.from_micro(state_micro["used_margin_micro"]),
            "free_margin": PreciseMath.from_micro(state_micro["free_margin_micro"]),
            "unrealized_pnl": PreciseMath.from_micro(state_micro["unrealized_pnl_micro"]),
        }

    def allocate_margin(self, amount: float) -> bool:
        """Locks margin for an opened position using exact integer arithmetic."""
        amount_micro = PreciseMath.to_micro(amount)
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT balance_micro, used_margin_micro FROM commander_account WHERE id = 1")
            row = cur.fetchone()
            balance = row["balance_micro"]
            used = row["used_margin_micro"]
            if (balance - used) < amount_micro:
                return False

            now = int(time.time())
            cur.execute(
                """
                UPDATE commander_account
                SET used_margin_micro = used_margin_micro + ?, updated_at = ?
                WHERE id = 1
                """,
                (amount_micro, now),
            )
            conn.commit()
            return True

    def release_margin_and_settle(self, allocated_margin: float, realized_pnl: float):
        """Releases margin and settles realized PnL directly into integer balance."""
        margin_micro = PreciseMath.to_micro(allocated_margin)
        pnl_micro = PreciseMath.to_micro(realized_pnl)
        with self._get_conn() as conn:
            cur = conn.cursor()
            now = int(time.time())
            cur.execute(
                """
                UPDATE commander_account
                SET balance_micro = MAX(0, balance_micro + ?),
                    used_margin_micro = MAX(0, used_margin_micro - ?),
                    updated_at = ?
                WHERE id = 1
                """,
                (pnl_micro, margin_micro, now),
            )
            conn.commit()
