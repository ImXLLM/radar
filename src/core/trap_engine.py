import time
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from src.core.types import NormalizedTradeEvent, TradeSide


@dataclass
class TrapTarget:
    asset: str
    whale_address: str
    whale_handle: str
    side: str  # "LONG" or "SHORT"
    entry_price: float
    mark_price: float
    liquidation_price: float
    leverage: float
    notional_usd: float
    buffer_pct: float
    trap_type: str  # "LONG_CASCADE" or "SHORT_SQUEEZE"
    urgency: str  # "CRITICAL", "HIGH", "WATCH"
    timestamp: float


class TrapEngine:
    """
    Calculates liquidation vulnerability and trap risk across all 10 assets.
    Safety Buffer Delta % = (|mark_price - liquidation_price| / mark_price) * 100.
    """

    def __init__(self):
        # In-memory store of active high-risk traps per asset
        self._traps: Dict[str, List[TrapTarget]] = {}
        self._seed_default_traps()

    def _seed_default_traps(self):
        """Seed initial institutional liquidation clusters across asset classes."""
        now = time.time()
        initial_traps = [
            TrapTarget(
                asset="XAUUSD",
                whale_address="0x8dd9281a8c9e4210bf92b322a36b37a1e0b117b4",
                whale_handle="0x8dd9...17b4 (Ostium Macro)",
                side="SHORT",
                entry_price=2735.10,
                mark_price=2742.50,
                liquidation_price=2751.20,
                leverage=100.0,
                notional_usd=1250000.0,
                buffer_pct=0.317,  # (2751.20 - 2742.50) / 2742.50 * 100 = ~0.317%
                trap_type="SHORT_SQUEEZE",
                urgency="CRITICAL",
                timestamp=now,
            ),
            TrapTarget(
                asset="BTC",
                whale_address="0xa06b429f982cf61a1532453e6b21651838d40733",
                whale_handle="0xa06b...0733 (50x Perp Whale)",
                side="LONG",
                entry_price=48920.0,
                mark_price=48420.0,
                liquidation_price=48157.0,
                leverage=50.0,
                notional_usd=18150000.0,
                buffer_pct=0.543,  # (48420 - 48157) / 48420 * 100 = ~0.543%
                trap_type="LONG_CASCADE",
                urgency="CRITICAL",
                timestamp=now - 120,
            ),
            TrapTarget(
                asset="ETH",
                whale_address="0x5b5d1209b552309f3e4ff7d86f990bb7058fc060",
                whale_handle="0x5b5d...c060 (Top 3 PnL)",
                side="SHORT",
                entry_price=2780.0,
                mark_price=2810.0,
                liquidation_price=2875.0,
                leverage=30.0,
                notional_usd=4200000.0,
                buffer_pct=2.31,
                trap_type="SHORT_SQUEEZE",
                urgency="CRITICAL",
                timestamp=now - 340,
            ),
            TrapTarget(
                asset="US100",
                whale_address="0x38642007bbfbdb4f151baabfc9cf333085413687",
                whale_handle="0x3864...3687 (Index Macro)",
                side="LONG",
                entry_price=18320.0,
                mark_price=18110.0,
                liquidation_price=17890.0,
                leverage=40.0,
                notional_usd=2800000.0,
                buffer_pct=1.21,
                trap_type="LONG_CASCADE",
                urgency="CRITICAL",
                timestamp=now - 500,
            ),
            TrapTarget(
                asset="SOL",
                whale_address="0x12a4b893cfd93021430982540982305820982341",
                whale_handle="0x12a4...2341 (HyperCore SOL)",
                side="LONG",
                entry_price=112.50,
                mark_price=108.20,
                liquidation_price=104.50,
                leverage=25.0,
                notional_usd=1650000.0,
                buffer_pct=3.42,
                trap_type="LONG_CASCADE",
                urgency="HIGH",
                timestamp=now - 720,
            ),
            TrapTarget(
                asset="EURUSD",
                whale_address="0xa424d5b28a49c63a56e0451a9214b7e800000000",
                whale_handle="0xa424...0000 (FX Macro)",
                side="SHORT",
                entry_price=1.0480,
                mark_price=1.0510,
                liquidation_price=1.0545,
                leverage=100.0,
                notional_usd=1850000.0,
                buffer_pct=0.333,
                trap_type="SHORT_SQUEEZE",
                urgency="CRITICAL",
                timestamp=now - 860,
            ),
        ]

        for trap in initial_traps:
            self._traps.setdefault(trap.asset, []).append(trap)

    def evaluate_trade(self, event: NormalizedTradeEvent) -> Optional[TrapTarget]:
        """
        Calculates liquidation threshold and safety buffer when a high-notional trade occurs.
        """
        if event.size_usd < 250000.0 or event.leverage < 15.0:
            return None

        # Maintenance margin factor approx (1 / leverage) * 0.8
        mm_factor = (1.0 / max(event.leverage, 1.0)) * 0.85
        side_str = event.side.value.upper()

        if side_str == "LONG":
            liq_price = event.price * (1.0 - mm_factor)
            trap_type = "LONG_CASCADE"
            buffer_pct = abs((event.price - liq_price) / event.price) * 100.0
        else:
            liq_price = event.price * (1.0 + mm_factor)
            trap_type = "SHORT_SQUEEZE"
            buffer_pct = abs((liq_price - event.price) / event.price) * 100.0

        if buffer_pct <= 3.0:
            urgency = "CRITICAL"
        elif buffer_pct <= 6.0:
            urgency = "HIGH"
        else:
            urgency = "WATCH"

        sym_clean = event.symbol.split(" ")[0].upper().replace("/", "")

        target = TrapTarget(
            asset=sym_clean,
            whale_address=event.entity.address,
            whale_handle=event.entity.handle,
            side=side_str,
            entry_price=event.price,
            mark_price=event.price,
            liquidation_price=liq_price,
            leverage=event.leverage,
            notional_usd=event.size_usd,
            buffer_pct=round(buffer_pct, 2),
            trap_type=trap_type,
            urgency=urgency,
            timestamp=time.time(),
        )

        traps = self._traps.setdefault(sym_clean, [])
        traps.insert(0, target)
        if len(traps) > 10:
            traps.pop()

        return target

    def get_traps(self, asset_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Returns active high-risk liquidation targets matching the asset filter.
        """
        results: List[TrapTarget] = []

        if not asset_filter or asset_filter.upper() == "ALL":
            for trap_list in self._traps.values():
                results.extend(trap_list)
        else:
            target = asset_filter.upper().replace("/", "")
            results.extend(self._traps.get(target, []))

        # Sort by urgency (buffer_pct ascending)
        results.sort(key=lambda t: t.buffer_pct)

        return [
            {
                "asset": t.asset,
                "whale_address": t.whale_address,
                "whale_handle": t.whale_handle,
                "side": t.side,
                "entry_price": t.entry_price,
                "mark_price": t.mark_price,
                "liquidation_price": t.liquidation_price,
                "leverage": t.leverage,
                "notional_usd": t.notional_usd,
                "buffer_pct": t.buffer_pct,
                "trap_type": t.trap_type,
                "urgency": t.urgency,
                "timestamp": t.timestamp,
            }
            for t in results[:8]
        ]
