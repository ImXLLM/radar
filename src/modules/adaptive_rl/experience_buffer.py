import json
import os
import sqlite3
import time
from typing import Dict, Any, List, Optional
from src.modules.adaptive_rl.mdp_types import StateVector, ActionType

DEFAULT_VAULT_DB = os.getenv(
    "KAIROS_VAULT_DB",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "kairos_vault.db"),
)


class ExperienceBuffer:
    """
    SQLite-backed Experience Replay Buffer for Reinforcement Learning.
    Stores MDP transition tuples: (transition_id, timestamp, state, action, reward, next_state, pnl).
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
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS rl_experience_buffer (
                    transition_id TEXT PRIMARY KEY,
                    timestamp INTEGER NOT NULL,
                    entity_address TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    action_taken TEXT NOT NULL,
                    reward REAL NOT NULL,
                    next_state_json TEXT,
                    realized_pnl REAL NOT NULL
                )
                """
            )
            conn.commit()

    def record_transition(
        self,
        transition_id: str,
        entity_address: str,
        state: StateVector,
        action: ActionType,
        reward: float,
        realized_pnl: float,
        next_state: Optional[StateVector] = None,
    ):
        now = int(time.time())
        s_json = json.dumps(state.to_list())
        ns_json = json.dumps(next_state.to_list()) if next_state else None

        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT OR REPLACE INTO rl_experience_buffer (
                    transition_id, timestamp, entity_address, state_json,
                    action_taken, reward, next_state_json, realized_pnl
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (transition_id, now, entity_address.lower(), s_json, action.value, reward, ns_json, realized_pnl),
            )
            conn.commit()

    def fetch_recent_transitions(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM rl_experience_buffer
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = cur.fetchall()
            return [
                {
                    "transition_id": r["transition_id"],
                    "timestamp": r["timestamp"],
                    "entity_address": r["entity_address"],
                    "state": json.loads(r["state_json"]),
                    "action": r["action_taken"],
                    "reward": r["reward"],
                    "pnl": r["realized_pnl"],
                }
                for r in rows
            ]

    def get_aggregate_stats(self) -> Dict[str, Any]:
        with self._get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(reward), 0.0), COALESCE(AVG(reward), 0.0)
                FROM rl_experience_buffer
                """
            )
            row = cur.fetchone()
            return {
                "total_transitions": row[0],
                "total_reward": round(row[1], 2),
                "avg_reward": round(row[2], 3),
            }
