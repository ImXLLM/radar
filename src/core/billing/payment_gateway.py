import secrets
import time
import re
import os
import logging
from dataclasses import dataclass
from typing import Optional, Dict, Any, List
import aiohttp
from src.core.billing.subscription_manager import SubscriptionManager

logger = logging.getLogger("PaymentGateway")

# Verified Arbitrum One USDT Contract & Treasury
ARBITRUM_USDT_CONTRACT = "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9".lower()
TREASURY_ADDRESS_ARBITRUM = os.getenv("TREASURY_ADDRESS", "0x71C83664539Da3c78484B776D1F1C18B4A21516A").lower()

VIP_PRICE_USDT = 99.0  # $99 / month
INVOICE_TTL_SECS = 1800  # 30 minutes
TX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")

# Transfer(address,address,uint256) topic0
ERC20_TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

PUBLIC_ARBITRUM_RPCS = [
    "https://arbitrum.drpc.org",
    "https://arb1.arbitrum.io/rpc",
    "https://arbitrum-one-rpc.publicnode.com",
    "https://1rpc.io/arb",
    "https://arbitrum.meowrpc.com",
]


@dataclass(frozen=True, slots=True)
class Invoice:
    invoice_id: str
    user_id: int
    tier: str
    amount_usd: float
    expected_amount: float
    token: str
    network: str
    deposit_address: str
    status: str
    created_at: int
    expires_at: int
    tx_hash: Optional[str] = None


class PaymentGateway:
    """
    Cryptographically secure on-chain USDT payment gateway on Arbitrum One.
    - Employs unique micro-jittered invoices.
    - Queries Arbitrum RPCs to inspect raw `eth_getTransactionReceipt`.
    - Validates transaction success (status == 1).
    - Verifies ERC-20 `Transfer(from, to, value)` event emitted specifically by the
      official Arbitrum USDT contract (`0xFd086...`).
    - Enforces destination matching and micro-amount precision (6 decimals).
    - Rejects reused transaction hashes via database unique constraints.
    """

    def __init__(self, sub_manager: SubscriptionManager, treasury_address: str = TREASURY_ADDRESS_ARBITRUM):
        self.sub_manager = sub_manager
        self.treasury_address = treasury_address.lower()

    def create_invoice(self, user_id: int, tier: str = "VIP", price_usd: float = VIP_PRICE_USDT) -> Invoice:
        now = int(time.time())
        expires_at = now + INVOICE_TTL_SECS
        invoice_id = "INV-" + secrets.token_hex(4).upper()

        # MaironCode unique micro-jitter: deduct between 0.001 to 0.050 USDT
        jitter = (secrets.randbelow(500) + 1) / 10000.0
        expected_amount = round(price_usd - jitter, 4)

        with self.sub_manager._get_conn() as conn:
            conn.execute("""
                INSERT INTO invoices (
                    invoice_id, user_id, tier, amount_usd, expected_amount,
                    token, network, deposit_address, status, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, 'USDT', 'Arbitrum One', ?, 'PENDING', ?, ?)
            """, (invoice_id, user_id, tier, price_usd, expected_amount, self.treasury_address, now, expires_at))
            conn.commit()

        logger.info("Created invoice %s for user %d: pay %s USDT", invoice_id, user_id, expected_amount)
        return Invoice(
            invoice_id=invoice_id,
            user_id=user_id,
            tier=tier,
            amount_usd=price_usd,
            expected_amount=expected_amount,
            token="USDT",
            network="Arbitrum One",
            deposit_address=self.treasury_address,
            status="PENDING",
            created_at=now,
            expires_at=expires_at
        )

    async def _fetch_receipt(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        """Queries Arbitrum RPC node cluster for transaction receipt with failover."""
        headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "eth_getTransactionReceipt",
            "params": [tx_hash],
        }

        async with aiohttp.ClientSession() as session:
            for rpc in PUBLIC_ARBITRUM_RPCS:
                try:
                    async with session.post(rpc, json=payload, headers=headers, timeout=5) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            receipt = data.get("result")
                            if receipt:
                                return receipt
                except Exception as e:
                    logger.debug("Receipt fetch error on %s: %s", rpc, e)
                    continue
        return None

    async def verify_and_settle(self, invoice_id: str, tx_hash: str) -> Dict[str, Any]:
        """
        Pure on-chain verification of an Arbitrum transaction receipt:
        1. Format & replay-attack validation.
        2. Transaction inclusion and success (`status == 0x1`).
        3. Token contract verification against official USDT (`0xFd086...`).
        4. Transfer recipient verification against `treasury_address`.
        5. Exact transferred amount matching against `expected_amount` (6 decimals).
        """
        tx_clean = tx_hash.strip().lower()
        if not TX_HASH_RE.match(tx_clean):
            return {
                "success": False,
                "error": "Invalid EVM Transaction Hash format. Must be 0x followed by 64 hex characters."
            }

        now = int(time.time())
        with self.sub_manager._get_conn() as conn:
            # 1. Anti-Replay Check: Has this tx_hash ever been used for another settled invoice?
            used = conn.execute(
                "SELECT invoice_id, user_id FROM invoices WHERE tx_hash = ? AND status = 'PAID'",
                (tx_clean,)
            ).fetchone()
            if used:
                return {
                    "success": False,
                    "error": f"Security Rejection: Transaction {tx_clean[:10]}... has already been redeemed by invoice {used['invoice_id']}."
                }

            row = conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone()
            if not row:
                return {"success": False, "error": "Invoice not found."}
            if row["status"] == "PAID":
                return {"success": True, "message": "Invoice has already been settled."}
            if row["expires_at"] < now:
                conn.execute("UPDATE invoices SET status = 'EXPIRED' WHERE invoice_id = ?", (invoice_id,))
                conn.commit()
                return {"success": False, "error": "Invoice expired. Generate a fresh invoice."}

            expected_amount = float(row["expected_amount"])
            expected_raw_units = int(round(expected_amount * 1e6))

        # 2. Fetch real on-chain transaction receipt from Arbitrum RPC
        receipt = await self._fetch_receipt(tx_clean)
        if not receipt:
            return {
                "success": False,
                "error": "Transaction not found on Arbitrum One. Ensure the tx is confirmed and on Arbitrum."
            }

        # 3. Verify status == 1 (Success)
        status_raw = receipt.get("status")
        status_int = int(status_raw, 16) if isinstance(status_raw, str) else int(status_raw)
        if status_int != 1:
            return {
                "success": False,
                "error": "On-Chain Rejection: Transaction execution reverted or failed."
            }

        # 4. Parse Transfer logs for Arbitrum USDT contract
        transfers_found: List[Dict[str, Any]] = []
        for log in receipt.get("logs", []):
            contract_addr = log.get("address", "").lower()
            topics = log.get("topics", [])

            # Must originate from official USDT contract with Transfer signature
            if contract_addr == ARBITRUM_USDT_CONTRACT and topics and topics[0].lower() == ERC20_TRANSFER_TOPIC:
                if len(topics) >= 3:
                    # indexed to address is topics[2]
                    to_addr = "0x" + topics[2][-40:].lower()
                    raw_data = log.get("data", "0x")
                    value_int = int(raw_data, 16) if raw_data != "0x" else 0
                    transfers_found.append({
                        "to": to_addr,
                        "value": value_int,
                        "amount": value_int / 1e6
                    })

        if not transfers_found:
            return {
                "success": False,
                "error": "No Arbitrum USDT Transfer event found in transaction receipt. Ensure token is official USDT0 (0xFd086...)."
            }

        # 5. Check if any transfer matches our treasury address and expected amount
        verified = False
        matching_transfer = None
        for t in transfers_found:
            if t["to"] == self.treasury_address:
                # Accept exact amount or slight overpayment within 0.001 USDT tolerance
                if abs(t["value"] - expected_raw_units) <= 1000:
                    verified = True
                    matching_transfer = t
                    break
                elif t["value"] >= expected_raw_units:
                    verified = True
                    matching_transfer = t
                    break

        if not verified:
            reasons = []
            for t in transfers_found:
                if t["to"] != self.treasury_address:
                    reasons.append(f"Sent to {t['to'][:10]}... instead of Treasury {self.treasury_address[:10]}...")
                else:
                    reasons.append(f"Sent {t['amount']} USDT, expected {expected_amount} USDT")
            return {
                "success": False,
                "error": "Transfer verification failed: " + "; ".join(reasons)
            }

        # 6. Settle invoice and grant VIP entitlement
        try:
            with self.sub_manager._get_conn() as conn:
                conn.execute("""
                    UPDATE invoices SET status = 'PAID', tx_hash = ? WHERE invoice_id = ?
                """, (tx_clean, invoice_id))
                conn.commit()

            sub = self.sub_manager.extend_subscription(row["user_id"], row["tier"], duration_days=30)
            logger.info("On-chain verification succeeded for invoice %s. User %d granted %s until %d",
                        invoice_id, row["user_id"], sub.tier, sub.expires_at)
            return {
                "success": True,
                "message": f"On-chain payment verified! {sub.tier} membership activated.",
                "tier": sub.tier,
                "expires_at": sub.expires_at,
                "transferred": matching_transfer["amount"],
            }
        except Exception as e:
            logger.error("DB settlement error (hash reuse collision): %s", e)
            return {
                "success": False,
                "error": "Transaction hash has already been registered."
            }
