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
    """Classify STT output into Hard Stop, High-Risk Ambiguity, or Soft Warning / Clean."""
    text = str(stt_data.get("text", "") or "").strip()
    status = str(stt_data.get("status", "") or "")
    val_status = str(stt_data.get("validation_status", "") or "")
    warnings = list(stt_data.get("warnings") or [])
    ambiguous_numbers = list(stt_data.get("ambiguous_numbers") or [])
    low_words = list(stt_data.get("low_confidence_words") or [])
    max_run = int(stt_data.get("max_token_run", 0) or 0)

    # 1. Hard Stop: empty/no speech or severe Whisper repetition loop
    if status == "no_speech" or val_status == "no_transcript" or not text:
        return DecisionOutcome(
            action="re_record",
            reason="stt_no_speech",
            clarification_prompt="صدایی تشخیص داده نشد. لطفاً دوباره و واضح‌تر صحبت کنید.",
        )

    if "consecutive_repetition" in warnings or max_run >= 4:
        return DecisionOutcome(
            action="re_record",
            reason="stt_repetition_hallucination",
            clarification_prompt="در تشخیص گفتار تکرار غیرعادی دیده شد. لطفاً جمله را دوباره بیان کنید.",
        )

    # 2. High-Risk Ambiguity: explicit numeric ambiguity or very low confidence on numeric/action tokens
    if "ambiguous_numeric_format" in warnings or ambiguous_numbers:
        return DecisionOutcome(
            action="clarify_stt",
            reason="stt_ambiguous_numeric_format",
            clarification_prompt="بخش عددی یا تاریخ در گفته شما با ابهام شنیده شد. لطفاً عدد دقیق را دوباره بگویید.",
        )

    for lw in low_words:
        word = str(lw.get("word", "") or "").strip()
        prob = float(lw.get("probability", 1.0) or 1.0)
        if prob < 0.55 and (_HAS_DIGIT_RE.search(word) or word in _HIGH_RISK_WORDS):
            return DecisionOutcome(
                action="clarify_stt",
                reason="stt_high_risk_low_confidence",
                clarification_prompt=f"در تشخیص عبارت «{word}» مطمئن نیستم. لطفاً همین بخش را دوباره بیان کنید.",
            )

    # 3. Soft Warning or Clean -> proceed to LLM (with stt_metadata attached for soft warnings)
    if val_status == "needs_review" or warnings:
        return DecisionOutcome(action="proceed_to_llm", reason="soft_warning_pass_through")

    return DecisionOutcome(action="proceed_to_llm", reason="stt_no_warning")
