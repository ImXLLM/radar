import os
import sqlite3
import time
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

DEFAULT_VAULT_DB = os.getenv("KAIROS_VAULT_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "kairos_vault.db"))


@dataclass
class VirtualPosition:
    position_id: str
    symbol: str
    side: str  # "LONG" or "SHORT"
    entry_price: float
    current_mark_price: float
    leverage: float
    margin_allocated: float
    notional_size: float
    pnl_usd: float
    pnl_pct: float
    status: str  # "OPEN" or "CLOSED"
    opened_at: int
    closed_at: Optional[int] = None
    whale_address: Optional[str] = None


class PositionTracker:
    """
    Manages active and historical virtual positions across all 10 assets.
    Computes mark-to-market PnL and executes auto-liquidation if loss reaches 90%.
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
                CREATE TABLE IF NOT EXISTS virtual_positions (
                    position_id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    current_mark_price REAL NOT NULL,
                    leverage REAL NOT NULL,
                    margin_allocated REAL NOT NULL,
                    notional_size REAL NOT NULL,
                    pnl_usd REAL NOT NULL,
                    pnl_pct REAL NOT NULL,
                    status TEXT NOT NULL,
                    opened_at INTEGER NOT NULL,
                    closed_at INTEGER,
                    whale_address TEXT
                )
                """
            )
            conn.commit()

    def open_position(
        self,
        position_id: str,
        symbol: str,
        side: str,
        entry_price: float,
        margin: float = 10.00,
        leverage: float = 20.0,
        whale_address: Optional[str] = None,
    ) -> VirtualPosition:
        notional = margin * leverage
        now = int(time.time())
        pos = VirtualPosition(
            position_id=position_id,
            symbol=symbol,
            side=side.upper(),
            entry_price=entry_price,
            current_mark_price=entry_price,
            leverage=leverage,
            margin_allocated=margin,
            notional_size=notional,
            pnl_usd=0.0,
            pnl_pct=0.0,
            status="OPEN",
            opened_at=now,
            whale_address=whale_address,
        )

        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO virtual_positions (
                    position_id, symbol, side, entry_price, current_mark_price,
                    leverage, margin_allocated, notional_size, pnl_usd, pnl_pct,
                    status, opened_at, whale_address
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pos.position_id,
                    pos.symbol,
                    pos.side,
                    pos.entry_price,
                    pos.current_mark_price,
                    pos.leverage,
                    pos.margin_allocated,
                    pos.notional_size,
                    pos.pnl_usd,
                    pos.pnl_pct,
                    pos.status,
                    pos.opened_at,
                    pos.whale_address,
                ),
            )
            conn.commit()
        return pos

    def update_mark_price(self, symbol: str, current_mark_price: float) -> List[VirtualPosition]:
        """Updates PnL across open positions for the given symbol. Liquidates if loss >= 90%."""
        liquidated: List[VirtualPosition] = []
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM virtual_positions
                WHERE symbol = ? AND status = 'OPEN'
                """,
                (symbol,),
            )
            rows = cur.fetchall()

            for r in rows:
                side = r["side"]
                entry = r["entry_price"]
                leverage = r["leverage"]
                margin = r["margin_allocated"]
                notional = r["notional_size"]

                if side == "LONG":
                    price_delta_pct = (current_mark_price - entry) / entry
                else:
                    price_delta_pct = (entry - current_mark_price) / entry

                pnl_pct = price_delta_pct * leverage * 100.0
                pnl_usd = (price_delta_pct * notional)

                # Check 90% liquidation protection
                if pnl_pct <= -90.0:
                    status = "LIQUIDATED"
                    pnl_usd = -margin * 0.90
                    pnl_pct = -90.0
                    closed_at = int(time.time())
                    cur.execute(
                        """
                        UPDATE virtual_positions
                        SET current_mark_price = ?, pnl_usd = ?, pnl_pct = ?, status = ?, closed_at = ?
                        WHERE position_id = ?
                        """,
                        (current_mark_price, pnl_usd, pnl_pct, status, closed_at, r["position_id"]),
                    )
                    liquidated.append(
                        VirtualPosition(
                            position_id=r["position_id"],
                            symbol=symbol,
                            side=side,
                            entry_price=entry,
                            current_mark_price=current_mark_price,
                            leverage=leverage,
                            margin_allocated=margin,
                            notional_size=notional,
                            pnl_usd=pnl_usd,
                            pnl_pct=pnl_pct,
                            status=status,
                            opened_at=r["opened_at"],
                            closed_at=closed_at,
                            whale_address=r["whale_address"],
                        )
                    )
                else:
                    cur.execute(
                        """
                        UPDATE virtual_positions
                        SET current_mark_price = ?, pnl_usd = ?, pnl_pct = ?
                        WHERE position_id = ?
                        """,
                        (current_mark_price, round(pnl_usd, 2), round(pnl_pct, 2), r["position_id"]),
                    )
            conn.commit()
        return liquidated

    def close_position(self, position_id: str, exit_price: float) -> Optional[VirtualPosition]:
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM virtual_positions WHERE position_id = ? AND status = 'OPEN'", (position_id,))
            r = cur.fetchone()
            if not r:
                return None

            side = r["side"]
            entry = r["entry_price"]
            leverage = r["leverage"]
            margin = r["margin_allocated"]
            notional = r["notional_size"]

            if side == "LONG":
                price_delta_pct = (exit_price - entry) / entry
            else:
                price_delta_pct = (entry - exit_price) / entry

            pnl_pct = price_delta_pct * leverage * 100.0
            pnl_usd = price_delta_pct * notional
            now = int(time.time())

            cur.execute(
                """
                UPDATE virtual_positions
                SET current_mark_price = ?, pnl_usd = ?, pnl_pct = ?, status = 'CLOSED', closed_at = ?
                WHERE position_id = ?
                """,
                (exit_price, round(pnl_usd, 2), round(pnl_pct, 2), now, position_id),
            )
            conn.commit()

            return VirtualPosition(
                position_id=position_id,
                symbol=r["symbol"],
                side=side,
                entry_price=entry,
                current_mark_price=exit_price,
                leverage=leverage,
                margin_allocated=margin,
                notional_size=notional,
                pnl_usd=round(pnl_usd, 2),
                pnl_pct=round(pnl_pct, 2),
                status="CLOSED",
                opened_at=r["opened_at"],
                closed_at=now,
                whale_address=r["whale_address"],
            )

    def get_open_positions(self) -> List[VirtualPosition]:
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM virtual_positions WHERE status = 'OPEN' ORDER BY opened_at DESC")
            rows = cur.fetchall()
            return [
                VirtualPosition(
                    position_id=r["position_id"],
                    symbol=r["symbol"],
                    side=r["side"],
                    entry_price=r["entry_price"],
                    current_mark_price=r["current_mark_price"],
                    leverage=r["leverage"],
                    margin_allocated=r["margin_allocated"],
                    notional_size=r["notional_size"],
                    pnl_usd=r["pnl_usd"],
                    pnl_pct=r["pnl_pct"],
                    status=r["status"],
                    opened_at=r["opened_at"],
                    whale_address=r["whale_address"],
                )
                for r in rows
            ]

    def get_total_unrealized_pnl(self) -> float:
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COALESCE(SUM(pnl_usd), 0.0) FROM virtual_positions WHERE status = 'OPEN'")
            return cur.fetchone()[0]
