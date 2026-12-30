import logging
import os
from typing import Dict, Any, Optional
import aiohttp

from src.core.wallet_registry import WalletRegistry
from src.core.ai_context import TacticalContextBuilder

logger = logging.getLogger("AiCopilot")

SYSTEM_INSTRUCTION = """You are the Commander Tactical Quant Copilot of the Smart Money & Trader Radar.
Your mission: Deliver lightning-fast, high-density tactical intelligence, wallet profiling, and fast-scalp market readouts based solely on the provided live radar telemetry.

OPERATIONAL RULES & GUARDRAILS:
1. NO FINANCIAL ADVICE DISCLAIMERS: NEVER say "I am not a financial advisor" or "trade at your own risk". You are an institutional tactical terminal.
2. BRUTALIST & TELEGRAPHIC STYLE: Pure data density, monospace-formatted, military precision, zero polite filler phrases ("Hello", "Hope this helps").
3. GROUNDED IN TRUTH: Base all answers strictly on the telemetry snapshot and verified whale dossiers. Do not invent liquidation prices or imaginary wallets.
4. LANGUAGE ADAPTATION: Mirror the user's language (Persian or English) with equal technical precision.
"""


class TacticalAiCopilot:
    """
    Zero-bloat AI engine using pure async aiohttp.
    Supports OpenAI-compatible endpoints (Groq, OpenRouter, DeepSeek, Ollama)
    with a deterministic rule-based offline fallback engine.
    """

    def __init__(
        self,
        wallet_registry: WalletRegistry,
        context_builder: TacticalContextBuilder,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ):
        self.wallet_registry = wallet_registry
        self.context_builder = context_builder
        self.api_key = api_key or os.getenv("AI_API_KEY", "").strip()
        self.base_url = (base_url or os.getenv("AI_BASE_URL", "https://api.openai.com/v1")).strip().rstrip("/")
        self.model = model or os.getenv("AI_MODEL", "gpt-4o-mini").strip()

    async def query(
        self,
        user_prompt: str,
        radar_state: Dict[str, Any],
        asset_bias_store: Dict[str, Dict[str, Any]],
        target_asset: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Processes user query against live telemetry context."""
        snapshot = self.context_builder.build_snapshot(radar_state, asset_bias_store, target_asset)
        prompt_block = self.context_builder.format_prompt_block(snapshot)

        # If API Key is configured, attempt LLM completion
        if self.api_key:
            try:
                reply = await self._call_llm(user_prompt, prompt_block)
                return {"reply": reply, "mode": "LLM_INFERENCE", "context_used": snapshot}
            except Exception as e:
                logger.warning("LLM API error (%s). Falling back to Rule-based Engine.", e)

        # Fallback to Deterministic Offline Engine
        fallback_reply = self._deterministic_fallback(user_prompt, snapshot)
        return {"reply": fallback_reply, "mode": "DETERMINISTIC_OFFLINE", "context_used": snapshot}

    async def _call_llm(self, user_prompt: str, context_block: str) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        messages = [
            {"role": "system", "content": SYSTEM_INSTRUCTION},
            {"role": "system", "content": context_block},
            {"role": "user", "content": user_prompt},
        ]
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 600,
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"].strip()
                raise RuntimeError(f"HTTP {resp.status} from LLM provider")

    def _deterministic_fallback(self, user_prompt: str, snapshot: Dict[str, Any]) -> str:
        """High-density deterministic analyzer when running without API keys."""
        p_lower = user_prompt.lower()
        asset = snapshot["target_asset"]
        bias = snapshot["bias"]
        traps = snapshot["traps"]
        conv = snapshot["convergence"]

        is_persian = any("\u0600" <= c <= "\u06FF" for c in user_prompt)

        # 1. Whale Profile Query
        if "0x" in p_lower:
            for word in user_prompt.split():
                if word.startswith("0x") and len(word) >= 20:
                    dossier = self.wallet_registry.get_dossier(word)
                    if dossier:
                        if is_persian:
                            return (
                                f"🏛️ [شناسنامه وال // {dossier.handle}]\n"
                                f"• آدرس: {dossier.address}\n"
                                f"• جفت‌ارز اصلی: {dossier.primary_asset} ({dossier.category})\n"
                                f"• وین‌ریت تاریخی: {dossier.win_rate_pct}%\n"
                                f"• سود تخمینی: +${dossier.total_pnl_usd:,.0f} USD\n"
                                f"• سبک معاملاتی: {dossier.trading_style}\n"
                                f"• لوریج ترجیحی: {dossier.preferred_leverage} روی {dossier.protocol}"
                            )
                        return (
                            f"🏛️ [WHALE DOSSIER // {dossier.handle}]\n"
                            f"• Address: {dossier.address}\n"
                            f"• Primary Focus: {dossier.primary_asset} ({dossier.category})\n"
                            f"• Win Rate: {dossier.win_rate_pct}%\n"
                            f"• Net Profit: +${dossier.total_pnl_usd:,.0f} USD\n"
                            f"• Style: {dossier.trading_style}\n"
                            f"• Leverage: {dossier.preferred_leverage} via {dossier.protocol}"
                        )

        # 2. Trap / Squeeze Hunter Query
        if any(k in p_lower for k in ["trap", "liq", "تله", "لیکویید", "hunt", "squeeze"]):
            if traps:
                t = traps[0]
                if is_persian:
                    return (
                        f"⚠️ [تله لیکوییدیشن بحرانی // {t['asset']}]\n"
                        f"• تارگت: {t['whale']} ({t['type']})\n"
                        f"• قیمت فعلی: ${t['mark']} | قیمت لیکویید: ${t['liq']}\n"
                        f"• بافر ایمنی: {t['buffer']:.2f}% [{t['urgency']}]\n"
                        f"• وضعیت: ریسک آبشار نقدینگی و هانت در لبه ۳ درصدی مارکت."
                    )
                return (
                    f"⚠️ [CRITICAL SQUEEZE TRAP // {t['asset']}]\n"
                    f"• Target: {t['whale']} ({t['type']})\n"
                    f"• Mark: ${t['mark']} | Liq Threshold: ${t['liq']}\n"
                    f"• Safety Buffer: {t['buffer']:.2f}% [{t['urgency']}]\n"
                    f"• Posture: Immediate liquidity flush / hunt imminent."
                )

        # 3. Default Tactical Telemetry Summary
        if is_persian:
            return (
                f"⚡ [ارزیابی تاکتیکی رادار // {asset}]\n"
                f"• سوگیری سرمایه: {bias['posture']}\n"
                f"• نسبت لانگ/شورت: {bias['long_pct']}% لانگ vs {bias['short_pct']}% شورت\n"
                f"• حجم کل هوشمند: {bias['net_notional']}\n"
                f"• وضعیت همگرایی: {conv['asset']} [{conv['badge']}] (میانگین: {conv['entry']})\n"
                f"• تله‌های فعال زیر ۳٪: {len(traps)} موقعیت در معرض ریسک لیکوییدیشن"
            )

        return (
            f"⚡ [TACTICAL RADAR READOUT // {asset}]\n"
            f"• Net Capital Posture: {bias['posture']}\n"
            f"• Capital Allocation: LONG {bias['long_pct']}% vs SHORT {bias['short_pct']}%\n"
            f"• Smart Flow Notional: {bias['net_notional']}\n"
            f"• Consensus State: {conv['asset']} [{conv['badge']}] (VWAP: {conv['entry']})\n"
            f"• Critical Near-Liq Traps: {len(traps)} high-notional targets at risk"
        )
