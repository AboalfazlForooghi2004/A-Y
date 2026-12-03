"""Orchestrator LLM layer: repairs ASR transcript text and chooses the optimal LLM pattern."""
from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import re
from typing import Any

import httpx

from .config import OrchestratorConfig

logger = logging.getLogger("orchestrator.planner")

_VALID_PATTERNS = ("single_call", "routing", "tool_agent")

_PLANNER_SYSTEM_PROMPT = (
    "You are the internal preprocessing and routing planner inside a Persian Voice Assistant Orchestrator.\n"
    "Given a raw Persian Speech-to-Text (STT) transcript (which may have phonetic/word-boundary ASR mistakes like 'پای تختی' instead of 'پایتخت' or 'از' instead of 'است'), do TWO jobs:\n"
    "1. fixed_text: Repair clear ASR phonetic, spacing, or spelling mistakes into clean, natural Persian WITHOUT answering the question, WITHOUT adding commentary, and WITHOUT altering numbers/intent unless clearly broken phonetics. If the text is already clean, return it unchanged.\n"
    "2. pattern: Choose the best downstream LLM execution plan from:\n"
    "   - 'tool_agent': for math calculations, current date/time/weekday queries, unit conversions, OR live market/exchange/gold/coin/crypto prices (e.g., دلار، یورو، تتر، طلا، سکه، انس، بیت‌کوین، اتریوم).\n"
    "   - 'routing': for multi-step reasoning, comparisons, planning, or analytical problems.\n"
    "   - 'single_call': for greetings, direct factual questions, definitions, summaries, or casual chat.\n"
    'Return ONLY valid JSON: {"fixed_text": "...", "pattern": "single_call|routing|tool_agent", "reason": "short English reason"}'
)


@dataclass(frozen=True)
class PlanOutcome:
    fixed_text: str
    pattern: str
    reason: str
    used_llm: bool
    latency_ms: float = 0.0


class OrchestratorPlanner:
    """Uses Gemini in the Orchestrator to clean STT text and select the AI execution plan."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, config: OrchestratorConfig, client: httpx.AsyncClient | None = None):
        self.config = config
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=4.0))

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def plan_and_repair(
        self,
        *,
        stt_text: str,
        history: list[dict[str, str]],
        fallback_pattern: str = "single_call",
    ) -> PlanOutcome:
        cleaned_input = stt_text.strip()
        if not cleaned_input or not self.config.gemini_api_key:
            return PlanOutcome(
                fixed_text=cleaned_input,
                pattern=fallback_pattern,
                reason="planner_bypassed_no_key",
                used_llm=False,
            )

        hist_snippet = ""
        if history:
            recent = history[-4:]
            hist_snippet = "Recent conversation context:\n" + "\n".join(
                f"- {m['role']}: {m['content'][:120]}" for m in recent
            ) + "\n\n"

        url = f"{self.BASE_URL}/{self.config.gemini_model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": _PLANNER_SYSTEM_PROMPT}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": f"{hist_snippet}Raw STT Persian text:\n{cleaned_input}"}],
                }
            ],
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.config.gemini_api_key,
        }

        import time
        t0 = time.perf_counter()
        try:
            resp = await self._client.post(url, headers=headers, json=payload)
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if resp.status_code >= 400:
                logger.warning("Planner Gemini HTTP %s; falling back", resp.status_code)
                return PlanOutcome(
                    fixed_text=cleaned_input,
                    pattern=fallback_pattern,
                    reason=f"planner_http_{resp.status_code}",
                    used_llm=False,
                    latency_ms=ms,
                )
            data = resp.json()
            parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            raw_json = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
            parsed = _parse_plan_json(raw_json)
            fixed = (parsed.get("fixed_text") or "").strip() or cleaned_input
            pat = str(parsed.get("pattern") or "").strip()
            if pat not in _VALID_PATTERNS:
                pat = fallback_pattern
            reason = str(parsed.get("reason") or "orchestrator_llm_plan").strip()
            return PlanOutcome(
                fixed_text=fixed,
                pattern=pat,
                reason=reason,
                used_llm=True,
                latency_ms=ms,
            )
        except Exception as exc:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.warning("Planner failed (%s); falling back", type(exc).__name__)
            return PlanOutcome(
                fixed_text=cleaned_input,
                pattern=fallback_pattern,
                reason=f"planner_error:{type(exc).__name__}",
                used_llm=False,
                latency_ms=ms,
            )


def _parse_plan_json(raw: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return {}
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}
