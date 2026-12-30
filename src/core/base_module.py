from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from src.core.types import NormalizedTradeEvent, TargetEntity


class BaseAssetModule(ABC):
    """
    Abstract Base Class / Trait defining an isolated domain asset module.
    Designed for 1:1 migration into a Rust `pub trait AssetModule: Send + Sync`.
    """

    @property
    @abstractmethod
    def symbol(self) -> str:
        """Domain asset symbol, e.g. 'XAU/USD', 'US100', 'BTC'."""
        pass

    @property
    @abstractmethod
    def tracked_entities(self) -> Dict[str, TargetEntity]:
        """Map of lowercase address to TargetEntity."""
        pass

    @abstractmethod
    def subscribe_requirements(self) -> Dict[str, Any]:
        """
        Returns subscription parameters:
        - protocol: 'HYPERLIQUID' or 'EVM'
        - addresses: list of contract addresses or user addresses
        - topics: list of log topics (if EVM)
        """
        pass

    @abstractmethod
    def decode_event(self, raw_payload: Dict[str, Any]) -> Optional[NormalizedTradeEvent]:
        """
        Pure mathematical decoder function.
        Decodes incoming raw payload into a NormalizedTradeEvent or returns None.
        """
        pass

    @abstractmethod
    def filter_event(self, event: NormalizedTradeEvent) -> bool:
        """
        Domain filter logic (e.g. minimum notional size, allowed entities).
        Returns True if the event passes criteria and should be alerted.
        """
        pass
