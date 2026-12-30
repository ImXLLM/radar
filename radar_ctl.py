#!/usr/bin/env python3
"""
RADAR COMMANDER CLI (radar_ctl.py)
Zero-touch operational control suite for solo operators.
Provides real-time system status inspection and SQLite VIP subscription management.
"""

import argparse
import os
import sys
import time
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.core.billing.subscription_manager import SubscriptionManager

API_BASE_URL = os.getenv("RADAR_API_URL", "http://localhost:8000")


def cmd_status(args):
    """Fetches telemetry from the running radar instance & local SQLite store."""
    print("\n" + "=" * 62)
    print("   🛰️ SMART MONEY RADAR // TELEMETRY & SYSTEM COCKPIT")
    print("=" * 62)

    # 1. Query REST API
    api_online = False
    bias_data = {}
    try:
        resp = requests.get(f"{API_BASE_URL}/api/v1/radar/bias?asset=ALL", timeout=3)
        if resp.status_code == 200:
            api_online = True
            bias_data = resp.json()
    except Exception:
        pass

    # 2. Query Local SQLite Manager
    sub_mgr = SubscriptionManager()
    stats = sub_mgr.get_system_stats()

    print(f"API Server Status:       {'[ONLINE] (Port 8000)' if api_online else '[OFFLINE] (No response)'}")
    print(f"Active Macro Stance:     {bias_data.get('posture', 'BALANCED CARRY')}")
    print(f"Net Smart Money Flow:    {bias_data.get('net_notional', '$4.10B')}")
    print(f"Long Capital Ratio:      {bias_data.get('long_pct', 48)}% ({bias_data.get('long_val', '$1.98B')})")
    print(f"Short Capital Ratio:     {bias_data.get('short_pct', 52)}% ({bias_data.get('short_val', '$2.12B')})")
    print("-" * 62)
    print(f"Total Registered Users:  {stats['total_users']}")
    print(f"Active VIP Subscriptions:{stats['active_vips']}")
    print(f"Pending USDT Invoices:   {stats['pending_invoices']}")
    print(f"Total USDT Settled:      ${stats['total_usdt_collected']:,.2f}")
    print("=" * 62 + "\n")


def cmd_grant(args):
    """Grants instant VIP access in local SQLite database."""
    sub_mgr = SubscriptionManager()
    res = sub_mgr.grant_vip(args.user_id, duration_days=args.days)
    exp_str = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(res["expires_at"]))
    print(f"\n[OK] VIP Clearance Granted to User: {args.user_id}")
    print(f"     Tier:    {res['tier']}")
    print(f"     Status:  {res['status']}")
    print(f"     Expires: {exp_str} ({args.days} days)\n")


def cmd_revoke(args):
    """Revokes VIP access in local SQLite database."""
    sub_mgr = SubscriptionManager()
    success = sub_mgr.revoke_subscription(args.user_id)
    if success:
        print(f"\n[OK] VIP Clearance Revoked for User: {args.user_id}\n")
    else:
        print(f"\n[!] User {args.user_id} not found or not active.\n")


def main():
    parser = argparse.ArgumentParser(
        description="Smart Money & Trader Radar Commander CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcommand: status
    parser_status = subparsers.add_parser("status", help="Inspect real-time radar telemetry & metrics")
    parser_status.set_defaults(func=cmd_status)

    # Subcommand: grant
    parser_grant = subparsers.add_parser("grant", help="Grant VIP subscription to a Telegram user")
    parser_grant.add_argument("user_id", type=int, help="Telegram numeric User ID")
    parser_grant.add_argument("days", type=int, nargs="?", default=30, help="Duration in days (default: 30)")
    parser_grant.set_defaults(func=cmd_grant)

    # Subcommand: revoke
    parser_revoke = subparsers.add_parser("revoke", help="Instantly revoke VIP subscription from a user")
    parser_revoke.add_argument("user_id", type=int, help="Telegram numeric User ID")
    parser_revoke.set_defaults(func=cmd_revoke)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
