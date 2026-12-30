from dataclasses import dataclass
from typing import Dict, Any, Tuple


@dataclass
class TokenSecurityProfile:
    token_address: str
    symbol: str
    lp_burned: bool
    mint_revoked: bool
    freeze_revoked: bool
    top_holders_share_pct: float
    buy_tax_pct: float
    sell_tax_pct: float


class AntiRugGuard:
    """
    Evaluates Solana Meme tokens against strict programmatic safety invariants:
    - LP tokens provably burned.
    - Mint authority permanently revoked.
    - Freeze authority permanently revoked.
    - Top 10 non-bonding-curve holders own <= 15% total supply.
    - 0% Buy and 0% Sell Tax (Honeypot protection).
    """

    MAX_TOP_HOLDERS_SHARE = 15.0
    MAX_TAX_ALLOWED = 0.0

    @classmethod
    def verify_token(cls, profile: TokenSecurityProfile) -> Tuple[bool, str]:
        if not profile.lp_burned:
            return False, "REJECTED: LP tokens not burned (High rugpull risk)"

        if not profile.mint_revoked:
            return False, "REJECTED: Mint authority active (Infinite supply inflation risk)"

        if not profile.freeze_revoked:
            return False, "REJECTED: Freeze authority active (Blacklist risk)"

        if profile.top_holders_share_pct > cls.MAX_TOP_HOLDERS_SHARE:
            return (
                False,
                f"REJECTED: Top 10 holders own {profile.top_holders_share_pct:.1f}% (Threshold <= {cls.MAX_TOP_HOLDERS_SHARE}%)",
            )

        if profile.buy_tax_pct > cls.MAX_TAX_ALLOWED or profile.sell_tax_pct > cls.MAX_TAX_ALLOWED:
            return (
                False,
                f"REJECTED: Honeypot tax detected (Buy: {profile.buy_tax_pct}%, Sell: {profile.sell_tax_pct}%)",
            )

        return True, "VERIFIED: Anti-Rug Safety Invariants Cleared"
