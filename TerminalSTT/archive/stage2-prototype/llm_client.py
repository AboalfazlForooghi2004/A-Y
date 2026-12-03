"""Optional downstream adapter; agree on the real API with the LLM teammate."""
import requests


def send_to_llm(result, endpoint, model, api_key=None):
    if result.get("status") != "ok" or not result.get("text", "").strip():
        raise ValueError("Do not send empty/no-speech transcripts to LLM")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    response = requests.post(endpoint, headers=headers,
                             json={"model": model, "messages": [{"role": "user", "content": result["text"]}]},
                             timeout=(5, 60))
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]
