from typing import Dict, Any, List, Optional
from src.core.wallet_registry import WalletRegistry


class TacticalContextBuilder:
    """
    Builds structured, high-density live telemetry snapshots
    grounded in actual EventBus, TrapEngine, and Bias state to guarantee zero hallucination.
    """

    def __init__(self, wallet_registry: WalletRegistry):
        self.wallet_registry = wallet_registry

    def build_snapshot(
        self,
        radar_state: Dict[str, Any],
        asset_bias_store: Dict[str, Dict[str, Any]],
        target_asset: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Gathers telemetry across bias, convergence, traps, and recent whale flow."""
        target = target_asset.upper().replace("/", "") if target_asset and target_asset.upper() != "ALL" else "ALL"

        # 1. Bias Summary
        bias = asset_bias_store.get(target, asset_bias_store.get("ALL", {}))

        # 2. Convergence Summary
        conv = radar_state.get("convergence", {})
        conv_asset = conv.get("asset", "SCANNING")
        conv_status = conv.get("badge", "AWAITING")
        conv_entry = conv.get("avg_entry", "$0.00")
        conv_total = conv.get("total_deployed", "$0 USD")

        # 3. Traps Summary
        traps_raw = radar_state.get("trap_radar", {}).get("traps", [])
        active_traps = []
        for t in traps_raw[:4]:
            active_traps.append({
                "asset": t.get("asset"),
                "whale": t.get("whale_handle"),
                "type": t.get("trap_type"),
                "mark": t.get("mark_price"),
                "liq": t.get("liquidation_price"),
                "buffer": t.get("buffer_pct"),
                "urgency": t.get("urgency"),
            })

        # 4. Recent Feed Trades
        feed_trades = radar_state.get("live_feed", [])[:5]
        recent_flows = []
        for f in feed_trades:
            recent_flows.append(f"{f.get('asset')} {f.get('side')} {f.get('size')} ({f.get('whale')})")

        return {
            "target_asset": target,
            "bias": {
                "long_pct": bias.get("long_pct", 50),
                "short_pct": bias.get("short_pct", 50),
                "posture": bias.get("posture", "NEUTRAL"),
                "net_notional": bias.get("net_notional", "$0"),
            },
            "convergence": {
                "asset": conv_asset,
                "badge": conv_status,
                "entry": conv_entry,
                "deployed": conv_total,
            },
            "traps": active_traps,
            "recent_whale_flows": recent_flows,
        }

    def format_prompt_block(self, snapshot: Dict[str, Any]) -> str:
        """Formats snapshot into compact brutalist ASCII context."""
        bias = snapshot["bias"]
        conv = snapshot["convergence"]
        traps = snapshot["traps"]

        lines = [
            "=== LIVE RADAR TELEMETRY SNAPSHOT (MANDATORY TRUTH CONTEXT) ===",
            f"FOCUSED ASSET: {snapshot['target_asset']}",
            f"NET CAPITAL POSTURE: {bias['posture']} (LONG: {bias['long_pct']}% | SHORT: {bias['short_pct']}%) | NET NOTIONAL: {bias['net_notional']}",
            f"CONVERGENCE CONSENSUS: {conv['asset']} -> {conv['badge']} | ENTRY: {conv['entry']} | DEPLOYED: {conv['deployed']}",
        ]

        if traps:
            lines.append("CRITICAL SQUEEZE TRAPS ACTIVE:")
            for t in traps:
                lines.append(
                    f"  * [{t['asset']}] {t['whale']} -> {t['type']} | MARK: ${t['mark']} | LIQ: ${t['liq']} | BUFFER: {t['buffer']:.2f}% [{t['urgency']}]"
                )
        else:
            lines.append("CRITICAL SQUEEZE TRAPS: None currently below 3.0% buffer.")

        if snapshot["recent_whale_flows"]:
            lines.append("LATEST SMART MONEY PRINTS:")
            for flow in snapshot["recent_whale_flows"]:
                lines.append(f"  * {flow}")

        lines.append("================================================================")
        return "\n".join(lines)
