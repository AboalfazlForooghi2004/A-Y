"""STT Reliability Decision Layer: Hard Stop vs. High-Risk Ambiguity vs. Soft Warning."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Literal

DecisionType = Literal["proceed_to_llm", "re_record", "clarify_stt"]

_HIGH_RISK_WORDS = {
    "هزار", "میلیون", "میلیارد", "درصد", "درجه", "ساعت", "دقیقه",
    "کیلومتر", "متر", "کیلوگرم", "گرم", "تاریخ", "تومان", "ریال",
    "تایید", "حذف", "لغو", "ثبت",
}
_HAS_DIGIT_RE = re.compile(r"\d")


@dataclass(frozen=True)
class DecisionOutcome:
    action: DecisionType
    reason: str
    clarification_prompt: str | None = None


def evaluate_stt_result(stt_data: dict[str, Any]) -> DecisionOutcome:
    """Classify STT output: Hard Stop on silence/repetition; allow Orchestrator LLM to repair soft warnings."""
    text = str(stt_data.get("text", "") or "").strip()
    status = str(stt_data.get("status", "") or "")
    val_status = str(stt_data.get("validation_status", "") or "")
    warnings = list(stt_data.get("warnings") or [])
    max_run = int(stt_data.get("max_token_run", 0) or 0)

    # 1. Hard Stop: empty/no speech or severe Whisper repetition loop
    if status == "no_speech" or val_status == "no_transcript" or not text:
        return DecisionOutcome(
            action="re_record",
            reason="stt_no_speech",
            clarification_prompt="صدایی تشخیص داده نشد. لطفاً دوباره صحبت کنید.",
        )

    if "consecutive_repetition" in warnings or max_run >= 4:
        return DecisionOutcome(
            action="re_record",
            reason="stt_repetition_hallucination",
            clarification_prompt="صدا واضح دریافت نشد. لطفاً دوباره بگویید.",
        )

    # 2. Soft Warning or Clean -> proceed to Orchestrator Text-Fixer + Main LLM
    if val_status == "needs_review" or warnings:
        return DecisionOutcome(action="proceed_to_llm", reason="soft_warning_pass_through")

    return DecisionOutcome(action="proceed_to_llm", reason="stt_no_warning")
