from typing import Dict, Any, Optional
from src.core.base_module import BaseAssetModule
from src.core.types import NormalizedTradeEvent, TargetEntity, ProtocolType, AssetCategory, TradeSide


class BnbCryptoModule(BaseAssetModule):
    """
    Isolated module for BNB.
    Tracks HyperCore Tendermint L1 WebSocket fills for BNB whales and high-volume trades.
    """

    def __init__(self):
        self._tracked_entities = {
            "0x5b5d1209b552309f3e4ff7d86f990bb7058fc060": TargetEntity(
                address="0x5b5d1209b552309f3e4ff7d86f990bb7058fc060",
                handle="Whale 0x5b5d",
                niche="Multi-Asset Perp Whale",
            ),
        }

    @property
    def symbol(self) -> str:
        return "BNB"

    @property
    def tracked_entities(self) -> Dict[str, TargetEntity]:
        return self._tracked_entities

    def subscribe_requirements(self) -> Dict[str, Any]:
        return {
            "protocol": "HYPERLIQUID",
            "users": list(self._tracked_entities.keys()),
            "coin": "BNB",
        }

    def decode_event(self, raw_payload: Dict[str, Any]) -> Optional[NormalizedTradeEvent]:
        try:
            if raw_payload.get("channel") != "userEvents":
                return None

            user_data = raw_payload.get("data", {})
            user_addr = user_data.get("user", "").lower()

            fills = user_data.get("fills", [])
            for fill in fills:
                coin = fill.get("coin", "")
                if coin != "BNB":
                    continue

                sz = float(fill.get("sz", 0))
                px = float(fill.get("px", 0))
                notional = sz * px
                dir_str = fill.get("dir", fill.get("side", ""))

                side = TradeSide.LONG if ("BUY" in dir_str.upper() or "LONG" in dir_str.upper()) else TradeSide.SHORT
                pnl = float(fill.get("closedPnl", 0))

                entity = self._tracked_entities.get(
                    user_addr,
                    TargetEntity(
                        address=user_addr,
                        handle=f"BNB Whale ({user_addr[:6]}...{user_addr[-4:]})",
                        niche="HyperCore BNB Whale",
                    ),
                )

                return NormalizedTradeEvent(
                    entity=entity,
                    protocol=ProtocolType.HYPERLIQUID,
                    category=AssetCategory.CRYPTO,
                    symbol="BNB",
                    side=side,
                    size_usd=notional,
                    price=px,
                    leverage=15.0,
                    realized_pnl_usd=pnl if pnl != 0 else None,
                )
            return None
        except Exception:
            return None

    def filter_event(self, event: NormalizedTradeEvent) -> bool:
        if event.entity.address in self._tracked_entities:
            return True
        return event.size_usd >= 75000.0
