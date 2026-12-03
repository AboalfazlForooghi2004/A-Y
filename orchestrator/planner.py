"""Orchestrator LLM layer: repairs ASR transcript text and chooses the optimal LLM pattern."""
from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import re
from typing import Any

import httpx

from shared.gemini_keys import normalize_key_pool
from shared.openai_fallback import call_openai_chat_completions

from .config import OrchestratorConfig

logger = logging.getLogger("orchestrator.planner")

_VALID_PATTERNS = ("single_call", "routing", "tool_agent")

_PLANNER_SYSTEM_PROMPT = (
    "You are the internal preprocessing and routing planner inside a Persian Voice Assistant Orchestrator.\n"
    "Given a raw Persian Speech-to-Text (STT) transcript (which may have phonetic/word-boundary ASR mistakes like 'پای تختی' instead of 'پایتخت' or 'از' instead of 'است'), do TWO jobs:\n"
    "1. fixed_text: Repair clear ASR phonetic, spacing, or spelling mistakes into clean, natural Persian WITHOUT answering the question, WITHOUT adding commentary, and WITHOUT altering numbers/intent unless clearly broken phonetics. If the text is already clean, return it unchanged.\n"
    "2. pattern: Choose the best downstream LLM execution plan from:\n"
    "   - 'tool_agent': for company HR/employee lookups (مانده مرخصی، چند روز مرخصی برایم مانده، تقویم کاری، ثبت مرخصی، آیا فردا/امروز/هفته بعد می‌توانم مرخصی بگیرم، هویت و کد کارمندی، جست‌وجوی آیین‌نامه مرخصی/ماموریت/هزینه‌ها)، math calculations, current/relative date/time/weekday queries (امروز، فردا، پس‌فردا، تعطیلی)، unit conversions, OR live market/exchange/gold/coin/crypto prices (e.g., دلار، یورو، تتر، طلا، سکه، انس، بیت‌کوین، اتریوم).\n"
    "   - 'routing': for multi-step reasoning, comparisons, planning, policy compliance analysis, or analytical problems.\n"
    "   - 'single_call': for greetings, direct factual questions, simple policy lookups, definitions, summaries, or casual chat.\n"
    'Return ONLY valid JSON: {"fixed_text": "...", "pattern": "single_call|routing|tool_agent", "reason": "short English reason"}'
)

_TOOL_HINT_KEYWORDS = (
    "مرخصی", "تقویم", "آیین", "ماموریت", "مأموریت", "هزینه", "کارمند", "سارا", "۱۰۴۲", "1042",
    "فردا", "پس‌فردا", "پس فردا", "هفته", "تعطیل", "امانده", "مانده",
    "دلار", "یورو", "تتر", "طلا", "سکه", "انس", "اونس", "بیت", "اتریوم", "ارز",
    "ساعت", "تاریخ", "امروز", "چندم", "تبدیل", "حساب", "ضرب", "تقسیم", "درصد",
)


def _heuristic_fallback_pattern(text: str, default_pattern: str) -> str:
    low = text.lower()
    if any(kw in low for kw in _TOOL_HINT_KEYWORDS):
        return "tool_agent"
    return default_pattern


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
    _RETRYABLE_STATUS = {429, 500, 502, 503, 504}

    def __init__(self, config: OrchestratorConfig, client: httpx.AsyncClient | None = None):
        self.config = config
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=4.0))
        self._keys: tuple[str, ...] = normalize_key_pool(config.gemini_api_key, config.gemini_api_keys)
        self._active_key_idx: int = 0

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
        keys = self._keys or normalize_key_pool(self.config.gemini_api_key, self.config.gemini_api_keys)
        has_backup = bool(self.config.backup_base_url and self.config.backup_api_key and self.config.backup_models)
        if not cleaned_input or (not keys and not has_backup):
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

        user_prompt = f"{hist_snippet}Raw STT Persian text:\n{cleaned_input}"
        url = f"{self.BASE_URL}/{self.config.gemini_model}:generateContent"
        contents = [{"role": "user", "parts": [{"text": user_prompt}]}]
        payload = {
            "systemInstruction": {"parts": [{"text": _PLANNER_SYSTEM_PROMPT}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
        }

        import time
        t0 = time.perf_counter()
        last_status: int | None = None
        last_exc: Exception | None = None

        if keys:
            start_idx = self._active_key_idx % len(keys)
            for offset in range(len(keys)):
                key_idx = (start_idx + offset) % len(keys)
                headers = {
                    "Content-Type": "application/json",
                    "x-goog-api-key": keys[key_idx],
                }
                has_next = offset + 1 < len(keys)
                try:
                    resp = await self._client.post(url, headers=headers, json=payload)
                    if resp.status_code in self._RETRYABLE_STATUS or (
                        resp.status_code in (401, 403) and (has_next or has_backup)
                    ):
                        last_status = resp.status_code
                        if has_next:
                            logger.warning("Planner Gemini key#%d HTTP %s; trying backup key", key_idx + 1, resp.status_code)
                            continue
                        logger.warning("Planner Gemini HTTP %s on all keys", resp.status_code)
                        break
                    if resp.status_code >= 400:
                        ms = round((time.perf_counter() - t0) * 1000.0, 2)
                        logger.warning("Planner Gemini HTTP %s; falling back", resp.status_code)
                        return PlanOutcome(
                            fixed_text=cleaned_input,
                            pattern=_heuristic_fallback_pattern(cleaned_input, fallback_pattern),
                            reason=f"planner_http_{resp.status_code}",
                            used_llm=False,
                            latency_ms=ms,
                        )
                    self._active_key_idx = key_idx
                    ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    data = resp.json()
                    parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                    raw_json = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                    return _outcome_from_json(raw_json, cleaned_input, fallback_pattern, ms)
                except Exception as exc:
                    last_exc = exc
                    if has_next:
                        logger.warning("Planner key#%d failed (%s); trying backup key", key_idx + 1, type(exc).__name__)
                        continue
                    logger.warning("Planner Gemini failed (%s)", type(exc).__name__)
                    break

        if has_backup:
            for model in self.config.backup_models[:4]:
                try:
                    logger.warning("Planner failing over to backup model=%s", model)
                    b = await call_openai_chat_completions(
                        client=self._client,
                        base_url=self.config.backup_base_url,
                        api_key=self.config.backup_api_key,
                        model=model,
                        system_prompt=_PLANNER_SYSTEM_PROMPT,
                        contents=contents,
                        temperature=0.0,
                        json_mode=True,
                    )
                    ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    return _outcome_from_json(b["text"], cleaned_input, fallback_pattern, ms)
                except Exception as exc:
                    last_exc = exc
                    logger.warning("Planner backup model %s failed (%s)", model, type(exc).__name__)
                    continue

        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        reason = f"planner_http_{last_status}" if last_status else f"planner_error:{type(last_exc).__name__}"
        return PlanOutcome(
            fixed_text=cleaned_input,
            pattern=_heuristic_fallback_pattern(cleaned_input, fallback_pattern),
            reason=reason,
            used_llm=False,
            latency_ms=ms,
        )


def _outcome_from_json(raw_json: str, cleaned_input: str, fallback_pattern: str, ms: float) -> PlanOutcome:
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


def _parse_plan_json(raw: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return {}
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}
