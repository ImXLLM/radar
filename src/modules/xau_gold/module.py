from typing import Dict, Any, Optional
from src.core.base_module import BaseAssetModule
from src.core.types import NormalizedTradeEvent, TargetEntity, ProtocolType, AssetCategory, TradeSide

# Gains Network Multi-Collateral Diamond on Arbitrum
GNS_DIAMOND = "0xff162c694eaa571f685030649814282ea457f169"
OSTIUM_ROUTER = "0x6a2c206d4eefd1d93b169db8364372b7a977598c"
GTRADE_GOLD_PAIR_INDEX = 90


class XauGoldModule(BaseAssetModule):
    """
    Isolated module for Gold (XAU/USD).
    Tracks gTrade Diamond pair 90 and Ostium precious metal whales.
    """

    def __init__(self):
        self._tracked_entities = {
            "0x8dd93b73dcd9a1d5501d54724f3a477e983117b4": TargetEntity(
                address="0x8dd93b73dcd9a1d5501d54724f3a477e983117b4",
                handle="Gold Scalper 0x8dd9",
                niche="XAU/USD High-Leverage Scalp",
            ),
            "0x4a129d2b2fae5d038e29a993e3dc5f52479e0000": TargetEntity(
                address="0x4a129d2b2fae5d038e29a993e3dc5f52479e0000",
                handle="Ostium Gold Pioneer",
                niche="XAU/USD Multi-Week Swing",
            ),
        }

    @property
    def symbol(self) -> str:
        return "XAU/USD"

    @property
    def tracked_entities(self) -> Dict[str, TargetEntity]:
        return self._tracked_entities

    def subscribe_requirements(self) -> Dict[str, Any]:
        return {
            "protocol": "EVM",
            "contracts": [GNS_DIAMOND, OSTIUM_ROUTER],
        }

    def decode_event(self, raw_payload: Dict[str, Any]) -> Optional[NormalizedTradeEvent]:
        try:
            raw_data = raw_payload.get("data", "0x")
            if raw_data.startswith("0x"):
                raw_data = raw_data[2:]
            data_bytes = bytes.fromhex(raw_data)
            if len(data_bytes) < 320:
                return None

            words = [data_bytes[i : i + 32] for i in range(0, len(data_bytes), 32)]

            trader_addr = None
            trade_start_idx = 0

            # Scan words for tracked address or first address
            for idx, word in enumerate(words[:16]):
                cand_addr = "0x" + word[-20:].hex().lower()
                if cand_addr in self._tracked_entities:
                    trader_addr = cand_addr
                    trade_start_idx = idx
                    break

            if not trader_addr:
                trader_addr = "0x" + words[0][-20:].hex().lower()

            pair_index = int.from_bytes(words[trade_start_idx + 2], "big")
            if pair_index != GTRADE_GOLD_PAIR_INDEX:
                return None

            raw_leverage = int.from_bytes(words[trade_start_idx + 3], "big")
            leverage = raw_leverage / 1000.0 if raw_leverage > 1000 else float(raw_leverage)

            is_long = bool(int.from_bytes(words[trade_start_idx + 5], "big"))
            collateral_type = int.from_bytes(words[trade_start_idx + 6], "big")
            raw_collateral = int.from_bytes(words[trade_start_idx + 8], "big")

            divisor = 1e6 if collateral_type == 3 else 1e18
            collateral_usd = raw_collateral / divisor
            notional_usd = collateral_usd * leverage

            raw_price = int.from_bytes(words[trade_start_idx + 9], "big")
            price = raw_price / 1e10

            entity = self._tracked_entities.get(
                trader_addr,
                TargetEntity(
                    address=trader_addr,
                    handle=f"Gold Whale ({trader_addr[:6]}...{trader_addr[-4:]})",
                    niche="XAU/USD Perp Specialist",
                ),
            )

            return NormalizedTradeEvent(
                entity=entity,
                protocol=ProtocolType.GTRADE,
                category=AssetCategory.COMMODITY,
                symbol="XAU/USD (Gold)",
                side=TradeSide.LONG if is_long else TradeSide.SHORT,
                size_usd=notional_usd,
                price=price,
                leverage=leverage,
                collateral_usd=collateral_usd,
                tx_hash=raw_payload.get("transactionHash"),
            )
        except Exception:
            return None

    def filter_event(self, event: NormalizedTradeEvent) -> bool:
        # Pass if it's our target or notional >= $100,000
        if event.entity.address in self._tracked_entities:
            return True
        return event.size_usd >= 100000.0
