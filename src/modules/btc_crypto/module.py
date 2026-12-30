from typing import Dict, Any, Optional
from src.core.base_module import BaseAssetModule
from src.core.types import NormalizedTradeEvent, TargetEntity, ProtocolType, AssetCategory, TradeSide


class BtcCryptoModule(BaseAssetModule):
    """
    Isolated module for BTC.
    Tracks HyperCore WebSocket fills for key BTC macro whales.
    """

    def __init__(self):
        self._tracked_entities = {
            "0xd8da6bf26964af9d7eed9e03e53415d37aa96045": TargetEntity(
                address="0xd8da6bf26964af9d7eed9e03e53415d37aa96045",
                handle="pension-usdt.eth",
                niche="Crypto Macro Swing / Hedge",
            ),
            "0x5b5d1209b552309f3e4ff7d86f990bb7058fc060": TargetEntity(
                address="0x5b5d1209b552309f3e4ff7d86f990bb7058fc060",
                handle="Whale 0x5b5d (Top 3 PnL)",
                niche="BTC/ETH High-Notional Swing",
            ),
        }

    @property
    def symbol(self) -> str:
        return "BTC"

    @property
    def tracked_entities(self) -> Dict[str, TargetEntity]:
        return self._tracked_entities

    def subscribe_requirements(self) -> Dict[str, Any]:
        return {
            "protocol": "HYPERLIQUID",
            "users": list(self._tracked_entities.keys()),
        }

    def decode_event(self, raw_payload: Dict[str, Any]) -> Optional[NormalizedTradeEvent]:
        try:
            if raw_payload.get("channel") != "userEvents":
                return None

            user_data = raw_payload.get("data", {})
            user_addr = user_data.get("user", "").lower()
            if user_addr not in self._tracked_entities:
                return None

            fills = user_data.get("fills", [])
            for fill in fills:
                coin = fill.get("coin", "")
                if coin != "BTC":
                    continue

                sz = float(fill.get("sz", 0))
                px = float(fill.get("px", 0))
                notional = sz * px
                dir_str = fill.get("dir", fill.get("side", ""))

                side = TradeSide.LONG if ("BUY" in dir_str.upper() or "LONG" in dir_str.upper()) else TradeSide.SHORT
                pnl = float(fill.get("closedPnl", 0))

                return NormalizedTradeEvent(
                    entity=self._tracked_entities[user_addr],
                    protocol=ProtocolType.HYPERLIQUID,
                    category=AssetCategory.CRYPTO,
                    symbol="BTC",
                    side=side,
                    size_usd=notional,
                    price=px,
                    leverage=20.0,
                    realized_pnl_usd=pnl if pnl != 0 else None,
                )
            return None
        except Exception:
            return None

    def filter_event(self, event: NormalizedTradeEvent) -> bool:
        return event.size_usd >= 50000.0
