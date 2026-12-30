from dataclasses import dataclass, field
from typing import Dict, List, Optional
import time


@dataclass
class CabalWallet:
    address: str
    handle: str
    historical_win_rate: float
    total_launches: int
    successful_pumps: int
    avg_multiple: float
    is_deployer: bool
    is_block0_sniper: bool
    last_active_ts: float = field(default_factory=time.time)


class CabalRegistry:
    """
    Decoupled Solana Insider Cabal & Jito Block-0 Sniper Wallet Registry.
    Tracks verified insiders and calculates dynamic pump hit rates.
    """

    def __init__(self):
        self._cabals: Dict[str, CabalWallet] = {}
        self._seed_canonical_cabals()

    def _seed_canonical_cabals(self):
        canonical = [
            CabalWallet(
                address="7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
                handle="Cabal-Alpha-1",
                historical_win_rate=82.0,
                total_launches=45,
                successful_pumps=37,
                avg_multiple=6.4,
                is_deployer=True,
                is_block0_sniper=False,
            ),
            CabalWallet(
                address="DfMxre4cKmvogbztvgPUtxcTrisDxY1CVZZcoGLW411W",
                handle="Sniper-Jito-0",
                historical_win_rate=78.5,
                total_launches=110,
                successful_pumps=86,
                avg_multiple=4.2,
                is_deployer=False,
                is_block0_sniper=True,
            ),
            CabalWallet(
                address="9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM",
                handle="Deployer-Whale",
                historical_win_rate=85.0,
                total_launches=28,
                successful_pumps=24,
                avg_multiple=9.1,
                is_deployer=True,
                is_block0_sniper=False,
            ),
        ]
        for c in canonical:
            self._cabals[c.address] = c

    def get_cabal(self, address: str) -> Optional[CabalWallet]:
        return self._cabals.get(address)

    def is_cabal_wallet(self, address: str) -> bool:
        return address in self._cabals

    def register_or_update(
        self,
        address: str,
        handle: str,
        won: bool,
        multiple: float = 1.0,
        is_sniper: bool = False,
    ) -> CabalWallet:
        if address in self._cabals:
            c = self._cabals[address]
            c.total_launches += 1
            if won:
                c.successful_pumps += 1
            c.historical_win_rate = round((c.successful_pumps / c.total_launches) * 100.0, 1)
            c.avg_multiple = round((c.avg_multiple + multiple) / 2.0, 2)
            c.last_active_ts = time.time()
            return c

        c = CabalWallet(
            address=address,
            handle=handle,
            historical_win_rate=100.0 if won else 0.0,
            total_launches=1,
            successful_pumps=1 if won else 0,
            avg_multiple=multiple,
            is_deployer=not is_sniper,
            is_block0_sniper=is_sniper,
            last_active_ts=time.time(),
        )
        self._cabals[address] = c
        return c

    def list_cabals(self) -> List[CabalWallet]:
        return sorted(self._cabals.values(), key=lambda x: x.historical_win_rate, reverse=True)
