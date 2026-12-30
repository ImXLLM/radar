from typing import Dict, Any, Optional
from src.core.base_module import BaseAssetModule
from src.core.types import NormalizedTradeEvent, TargetEntity, ProtocolType, AssetCategory, TradeSide

GNS_DIAMOND = "0xff162c694eaa571f685030649814282ea457f169"
GTRADE_DOW_PAIR_INDEX = 89  # DIA / US30


class Us30DowModule(BaseAssetModule):
    """
    Isolated module for US30 (Dow Jones).
    Tracks gTrade Diamond pair 89 (DIA/US30) on Arbitrum One.
    """

    def __init__(self):
        self._tracked_entities = {
            "0x38642007bbfbdb4f151baabfc9cf333085413687": TargetEntity(
                address="0x38642007bbfbdb4f151baabfc9cf333085413687",
                handle="Macro Trend 0x3864",
                niche="US30 & Index Macro Trend",
            ),
        }

    @property
    def symbol(self) -> str:
        return "US30"

    @property
    def tracked_entities(self) -> Dict[str, TargetEntity]:
        return self._tracked_entities

    def subscribe_requirements(self) -> Dict[str, Any]:
        return {
            "protocol": "EVM",
            "contracts": [GNS_DIAMOND],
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

            for idx, word in enumerate(words[:16]):
                cand_addr = "0x" + word[-20:].hex().lower()
                if cand_addr in self._tracked_entities:
                    trader_addr = cand_addr
                    trade_start_idx = idx
                    break

            if not trader_addr:
                trader_addr = "0x" + words[0][-20:].hex().lower()

            pair_index = int.from_bytes(words[trade_start_idx + 2], "big")
            if pair_index != GTRADE_DOW_PAIR_INDEX:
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
                    handle=f"US30 Whale ({trader_addr[:6]}...{trader_addr[-4:]})",
                    niche="US30 Dow Specialist",
                ),
            )

            return NormalizedTradeEvent(
                entity=entity,
                protocol=ProtocolType.GTRADE,
                category=AssetCategory.INDEX,
                symbol="US30",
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
        if event.entity.address in self._tracked_entities:
            return True
        return event.size_usd >= 100000.0
