from pathlib import Path
import tempfile

from orchestrator.decision import evaluate_stt_result
from orchestrator.store import SessionStore


def test_decision_layer_three_levels():
    # Hard Stop: no_speech
    d1 = evaluate_stt_result({"status": "no_speech", "validation_status": "no_transcript", "text": ""})
    assert d1.action == "re_record"

    # Hard Stop: repetition
    d2 = evaluate_stt_result(
        {"status": "ok", "validation_status": "needs_review", "text": "سلام سلام سلام سلام", "warnings": ["consecutive_repetition"], "max_token_run": 4}
    )
    assert d2.action == "re_record"

    # Soft Warning (including numeric/low confidence) -> proceeds to Orchestrator Text-Fixer + Main LLM
    d3 = evaluate_stt_result(
        {"status": "ok", "validation_status": "needs_review", "text": "هوای امروز چطور است", "warnings": ["low_word_confidence"], "low_confidence_words": [{"word": "چطور", "probability": 0.69}]}
    )
    assert d3.action == "proceed_to_llm"
    assert d3.reason == "soft_warning_pass_through"

    # Clean STT -> proceeds to LLM
    d4 = evaluate_stt_result(
        {"status": "ok", "validation_status": "no_warning", "text": "سلام", "warnings": []}
    )
    assert d4.action == "proceed_to_llm"
    assert d4.reason == "stt_no_warning"


def test_session_store_cross_pattern_history():
    with tempfile.TemporaryDirectory() as tmp:
        store = SessionStore(Path(tmp) / "sessions.db", max_history_turns=2)
        try:
            store.append_turn(session_id="s1", request_id="r1", user_text="سوال ۱", assistant_text="جواب ۱", pattern="single_call")
            store.append_turn(session_id="s1", request_id="r2", user_text="سوال ۲", assistant_text="جواب ۲", pattern="routing", route="reasoning")
            store.append_turn(session_id="s1", request_id="r3", user_text="سوال ۳", assistant_text="جواب ۳", pattern="tool_agent")
            hist = store.get_history("s1")
            # max_history_turns=2 -> 4 messages kept (turns 2 and 3)
            assert len(hist) == 4
            assert hist[0]["content"] == "سوال ۲"
            assert hist[-1]["content"] == "جواب ۳"
        finally:
            store.close()
