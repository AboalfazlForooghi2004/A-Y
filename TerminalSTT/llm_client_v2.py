"""Client-side adapter; contract must be agreed with LLM teammate."""
import requests

def build_llm_payload(result, source="audio_file"):
    if result.get("status") != "ok" or not result.get("text", "").strip():
        return None
    return {"request_id": result.get("request_id"), "source": source,
            **{k: result[k] for k in ("language", "text", "status", "validation_status", "warnings", "low_confidence_words", "ambiguous_numbers")}}

def send_to_llm(result, llm_url, source="audio_file", api_key=None):
    payload = build_llm_payload(result, source)
    if payload is None:
        return None
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    response = requests.post(llm_url, json=payload, headers=headers, timeout=(5, 30))
    response.raise_for_status()
    return response.json()
