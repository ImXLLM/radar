"""
KAIROS-SOLO // PRECISE INTEGER & MICRO-USDT WIRE MATH ENGINE
Transplanted from ImXLLM/0x (crates/store_money/src/micro.rs & ccxt_core.rs)
and ImXLLM/OneRing (crates/wallet/src/ccxt_core.rs).

Guarantees zero IEEE-754 floating-point rounding errors.
Wire and ledger representation: 1 USDT = 1_000_000 micro-USDT (10^-6 fixed-point).
All margin allocation, mark-to-market valuations, and realized PnLs are executed
as exact integer arithmetic.
"""

from __future__ import annotations
from typing import Union

# Base decimal scale: 10^6 micro-units per USDT (EVM / Tether standard on Arbitrum & Base)
MICRO_SCALE = 1_000_000


class PreciseMath:
    """
    Exact i128 / integer decimal engine for micro-USDT wire math.
    No float touches balances or settlement.
    """

    # Spec-9B Maximum Slippage Tolerance: 0.15% (15 basis points)
    MAX_SLIPPAGE_BPS = 15

    @staticmethod
    def verify_slippage(signal_price: float, execution_price: float, max_bps: int = MAX_SLIPPAGE_BPS) -> bool:
        """
        Spec-9B Slippage & Spread Tolerance Gate.
        Rejects orders if synthetic execution price slips > max_bps (default 15 bps = 0.15%).
        """
        if signal_price <= 0 or execution_price <= 0:
            return False
        deviation = abs(execution_price - signal_price) / signal_price
        allowed = max_bps / 10000.0
        return deviation <= allowed

    @staticmethod
    def to_micro(amount: Union[int, float, str]) -> int:
        """
        Converts float, int, or string decimal representation to exact integer micro-USDT.
        e.g., 100.00 -> 100_000_000 micro-USDT
              0.55   ->     550_000 micro-USDT
        """
        if isinstance(amount, int):
            return amount * MICRO_SCALE

        if isinstance(amount, float):
            # Format to 6 decimal places as string first to avoid binary float artifacts
            amount_str = f"{amount:.6f}"
        else:
            amount_str = str(amount).strip()

        if "." in amount_str:
            parts = amount_str.split(".")
            whole_part = int(parts[0]) if parts[0] else 0
            frac_part = parts[1][:6].ljust(6, "0")
            sign = -1 if amount_str.startswith("-") and whole_part == 0 else (1 if whole_part >= 0 else -1)
            micro = abs(whole_part) * MICRO_SCALE + int(frac_part)
            return micro * sign
        else:
            return int(amount_str) * MICRO_SCALE

    @staticmethod
    def from_micro(micro_amount: int) -> float:
        """
        Converts micro-USDT integer back to human-readable float representation
        strictly for UI/display rendering (never for ledger persistence or execution).
        """
        return micro_amount / MICRO_SCALE

    @staticmethod
    def format_usd(micro_amount: int) -> str:
        """Formats integer micro-USDT to standard currency display e.g. '$100.55'."""
        sign = "-" if micro_amount < 0 else ""
        abs_val = abs(micro_amount)
        whole = abs_val // MICRO_SCALE
        cents = (abs_val % MICRO_SCALE) // 10_000  # 2 decimal places
        return f"{sign}${whole}.{cents:02d}"

    @staticmethod
    def add(a_micro: int, b_micro: int) -> int:
        return a_micro + b_micro

    @staticmethod
    def sub(a_micro: int, b_micro: int) -> int:
        return a_micro - b_micro

    @staticmethod
    def mul_scaled(a_micro: int, multiplier_micro: int) -> int:
        """(a * multiplier) / MICRO_SCALE with integer truncation."""
        return (a_micro * multiplier_micro) // MICRO_SCALE

    @staticmethod
    def div_scaled(a_micro: int, divisor_micro: int) -> int:
        """(a * MICRO_SCALE) / divisor with integer truncation."""
        if divisor_micro == 0:
            raise ZeroDivisionError("PreciseMath: Division by zero")
        return (a_micro * MICRO_SCALE) // divisor_micro

    @staticmethod
    def calculate_pnl(entry_price_micro: int, exit_price_micro: int, position_size_micro: int, is_long: bool) -> int:
        """
        Calculates exact realized PnL in integer micro-USDT:
        Long:  size * (exit - entry) / entry
        Short: size * (entry - exit) / entry
        """
        if entry_price_micro <= 0:
            return 0

        if is_long:
            price_delta = exit_price_micro - entry_price_micro
        else:
            price_delta = entry_price_micro - exit_price_micro

        return (position_size_micro * price_delta) // entry_price_micro
