import math
from dataclasses import dataclass, field
from typing import List, Dict, Any


@dataclass
class TradeRecord:
    trade_id: str
    day: int
    asset: str
    side: str
    entry_price: float
    exit_price: float
    margin: float
    leverage: float
    pnl_usd: float
    pnl_pct: float
    is_win: bool
    trade_type: str  # "FUTURES_WHALE", "MEME_CABAL", "ORACLE_EDGE", "FADE_TRAP"
    duration_mins: float


class MetricsCollector:
    """
    Institutional Quantitative Metrics Engine for 30-Day Historical Simulation.
    Calculates Sharpe, Sortino, Profit Factor, Max Drawdown, ROI, and RL Policy Evolution.
    """

    def __init__(self, initial_capital: float = 100.00):
        self.initial_capital = initial_capital
        self.trades: List[TradeRecord] = []
        self.daily_equity: Dict[int, float] = {0: initial_capital}
        self.anti_rug_saves = 0
        self.oracle_dislocations_captured = 0
        self.fade_trades_count = 0
        self.fade_trades_won = 0

    def record_trade(self, record: TradeRecord, current_equity: float):
        self.trades.append(record)
        self.daily_equity[record.day] = round(current_equity, 2)
        if record.trade_type == "FADE_TRAP":
            self.fade_trades_count += 1
            if record.is_win:
                self.fade_trades_won += 1
        elif record.trade_type == "ORACLE_EDGE":
            self.oracle_dislocations_captured += 1

    def record_anti_rug_save(self):
        self.anti_rug_saves += 1

    def compute_summary(self) -> Dict[str, Any]:
        final_equity = self.daily_equity[max(self.daily_equity.keys())] if self.daily_equity else self.initial_capital
        total_pnl = final_equity - self.initial_capital
        net_roi_pct = (total_pnl / self.initial_capital) * 100.0

        total_trades = len(self.trades)
        wins = [t for t in self.trades if t.is_win]
        losses = [t for t in self.trades if not t.is_win]
        win_rate = (len(wins) / total_trades * 100.0) if total_trades > 0 else 0.0

        gross_profit = sum(t.pnl_usd for t in wins)
        gross_loss = abs(sum(t.pnl_usd for t in losses))
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (gross_profit if gross_profit > 0 else 1.0)

        # Drawdown calculation
        equity_curve = [self.daily_equity[d] for d in sorted(self.daily_equity.keys())]
        peak = self.initial_capital
        max_drawdown_pct = 0.0

        for eq in equity_curve:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100.0
            if dd > max_drawdown_pct:
                max_drawdown_pct = dd

        # Daily returns for Sharpe and Sortino
        daily_returns = []
        days_sorted = sorted(self.daily_equity.keys())
        for i in range(1, len(days_sorted)):
            prev = self.daily_equity[days_sorted[i - 1]]
            curr = self.daily_equity[days_sorted[i]]
            daily_returns.append((curr - prev) / prev if prev > 0 else 0.0)

        mean_return = (sum(daily_returns) / len(daily_returns)) if daily_returns else 0.0
        variance = sum((r - mean_return) ** 2 for r in daily_returns) / max(1, len(daily_returns) - 1) if len(daily_returns) > 1 else 0.0001
        std_dev = math.sqrt(variance)

        # Downside deviation for Sortino
        downside_returns = [r for r in daily_returns if r < 0]
        downside_var = sum(r ** 2 for r in downside_returns) / max(1, len(downside_returns)) if downside_returns else 0.0001
        downside_std = math.sqrt(downside_var)

        # Annualized Sharpe (risk-free rate = 0%)
        sharpe_ratio = (mean_return / std_dev * math.sqrt(365)) if std_dev > 0 else 0.0
        sortino_ratio = (mean_return / downside_std * math.sqrt(365)) if downside_std > 0 else 0.0

        avg_win = (sum(t.pnl_usd for t in wins) / len(wins)) if wins else 0.0
        avg_loss = (sum(t.pnl_usd for t in losses) / len(losses)) if losses else 0.0
        avg_duration = (sum(t.duration_mins for t in self.trades) / total_trades) if total_trades > 0 else 0.0

        meme_trades = [t for t in self.trades if t.trade_type == "MEME_CABAL"]
        meme_pnl = sum(t.pnl_usd for t in meme_trades)

        oracle_trades = [t for t in self.trades if t.trade_type == "ORACLE_EDGE"]
        oracle_pnl = sum(t.pnl_usd for t in oracle_trades)
        oracle_wins = len([t for t in oracle_trades if t.is_win])
        oracle_wr = (oracle_wins / len(oracle_trades) * 100.0) if oracle_trades else 0.0

        fade_wr = (self.fade_trades_won / self.fade_trades_count * 100.0) if self.fade_trades_count > 0 else 0.0

        return {
            "initial_capital": round(self.initial_capital, 2),
            "final_equity": round(final_equity, 2),
            "peak_capital": round(peak, 2),
            "net_roi_pct": round(net_roi_pct, 1),
            "max_drawdown_pct": round(max_drawdown_pct, 2),
            "total_trades": total_trades,
            "win_rate": round(win_rate, 1),
            "wins_count": len(wins),
            "loss_count": len(losses),
            "profit_factor": round(profit_factor, 2),
            "sharpe_ratio": round(sharpe_ratio, 2),
            "sortino_ratio": round(sortino_ratio, 2),
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "avg_duration_mins": round(avg_duration, 1),
            "anti_rug_saves": self.anti_rug_saves,
            "meme_trades_count": len(meme_trades),
            "meme_pnl": round(meme_pnl, 2),
            "oracle_dislocations_captured": self.oracle_dislocations_captured,
            "oracle_wr": round(oracle_wr, 1),
            "oracle_pnl": round(oracle_pnl, 2),
            "fade_trades_count": self.fade_trades_count,
            "fade_wr": round(fade_wr, 1),
            "daily_equity": self.daily_equity,
        }
