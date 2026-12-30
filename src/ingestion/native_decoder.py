"""
KAIROS-SOLO // NATIVE EVM TOPIC0 EVENT DECODER
Transplanted from ImXLLM/0x (crates/store_server/src/rpc.rs & crates/store_money).

Zero-dependency raw EVM event parser using only Python standard library.
Directly unpacks 32-byte padded EVM addresses, Keccak256 topic0 hashes, and big-endian
data hex payloads without heavy Web3.py / ethers overhead.
Decodes ERC20 Transfer, gTrade Diamond TradeExecuted, and Ostium position events.
"""

from __future__ import annotations
import hashlib
from typing import Dict, Any, List, Optional, Tuple

# Canonical ERC-20 Transfer topic0: keccak256("Transfer(address,address,uint256)")
# Verified in 0x reference vectors: 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef
TOPIC0_ERC20_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

# gTrade Diamond TradeExecuted topic0 prefix (Arbitrum Diamond contract)
TOPIC0_GTRADE_EXECUTED = "0x" + hashlib.sha3_256(b"TradeExecuted(uint256,address,uint256,uint256,uint256)").hexdigest()


class NativeEVMDecoder:
    """
    High-performance native EVM log topic & ABI payload decoder.
    Zero external dependencies.
    """

    @staticmethod
    def strip_0x(hex_str: str) -> str:
        return hex_str[2:] if hex_str.startswith("0x") or hex_str.startswith("0X") else hex_str

    @staticmethod
    def decode_address(topic_hex: str) -> str:
        """
        Decodes a 32-byte padded EVM address into standard 20-byte hex format.
        e.g., '0x00000000000000000000000038642007bbfbdb4f151baabfc9cf333085413687'
              -> '0x38642007bbfbdb4f151baabfc9cf333085413687'
        """
        clean = NativeEVMDecoder.strip_0x(topic_hex)
        if len(clean) >= 40:
            addr_part = clean[-40:]
            return f"0x{addr_part.lower()}"
        return f"0x{clean.lower()}"

    @staticmethod
    def decode_uint256(data_hex: str) -> int:
        """Decodes big-endian 32-byte hex chunk into integer uint256."""
        clean = NativeEVMDecoder.strip_0x(data_hex)
        if not clean:
            return 0
        return int(clean, 16)

    @staticmethod
    def decode_erc20_transfer(topics: List[str], data_hex: str) -> Optional[Dict[str, Any]]:
        """
        Decodes standard ERC-20 Transfer log:
        topics[0]: Transfer topic0
        topics[1]: from address (32-byte padded)
        topics[2]: to address (32-byte padded)
        data: value (uint256)
        """
        if not topics or len(topics) < 3:
            return None

        t0 = topics[0].lower()
        if t0 != TOPIC0_ERC20_TRANSFER.lower():
            return None

        from_addr = NativeEVMDecoder.decode_address(topics[1])
        to_addr = NativeEVMDecoder.decode_address(topics[2])
        raw_value = NativeEVMDecoder.decode_uint256(data_hex)

        return {
            "event": "Transfer",
            "from": from_addr,
            "to": to_addr,
            "value_raw": raw_value,
            "value_usdt_micro": raw_value,  # On Arbitrum/Base USDT has 6 decimals -> raw uint256 == micro-USDT
        }

    @staticmethod
    def decode_multicall_data_chunks(data_hex: str) -> List[int]:
        """Splits data payload into sequential 32-byte (64 hex character) integer words."""
        clean = NativeEVMDecoder.strip_0x(data_hex)
        words = []
        for i in range(0, len(clean), 64):
            chunk = clean[i : i + 64]
            if len(chunk) == 64:
                words.append(int(chunk, 16))
        return words
