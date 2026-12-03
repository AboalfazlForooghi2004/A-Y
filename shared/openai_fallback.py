"""OpenAI-compatible fallback gateway client and Gemini<->OpenAI message/tool translator."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
from typing import Any

import httpx

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

DEFAULT_BACKUP_LLM_MODELS: tuple[str, ...] = (
    "cx/gpt-5.6-luna",
    "glm/glm-5.3-flash",
    "cx/gpt-6-luna",
    "cx/gpt-5.6-sol",
    "glm/glm-5.4",
    "cx/gpt-6.2-sol",
    "cx/gpt-6.1-sol",
    "cx/gpt-6.1-terra",
    "cx/gpt-5.6-terra",
    "glm/glm-5.3",
    "oc/deepseek-v4.1-flash-free",
    "oc/glm-5.3-flash-free",
)


@dataclass(frozen=True)
class BackupGatewaySettings:
    base_url: str = ""
    api_key: str = ""
    models: tuple[str, ...] = ()

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.api_key and self.models)


def parse_model_list(models_csv: str) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for part in re.split(r"[,;\s]+", (models_csv or "").strip()):
        m = part.strip()
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return tuple(out)


def resolve_backup_gateway_from_env() -> BackupGatewaySettings:
    base = os.getenv("BACKUP_LLM_BASE_URL", "").strip().rstrip("/")
    key = os.getenv("BACKUP_LLM_API_KEY", "").strip()
    raw_models = os.getenv("BACKUP_LLM_MODELS", "").strip()
    models = parse_model_list(raw_models) if raw_models else (DEFAULT_BACKUP_LLM_MODELS if (base and key) else ())
    return BackupGatewaySettings(base_url=base, api_key=key, models=models)


def gemini_to_openai_messages(
    system_prompt: str,
    contents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert Gemini systemInstruction + contents (including functionCall/Response) to OpenAI messages."""
    messages: list[dict[str, Any]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})

    last_tool_calls: list[tuple[str, str]] = []
    synth_counter = 0

    for msg in contents:
        raw_role = msg.get("role", "user")
        role = "assistant" if raw_role == "model" else raw_role
        parts = msg.get("parts") or []

        fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
        fn_resps = [p["functionResponse"] for p in parts if isinstance(p, dict) and "functionResponse" in p]
        text_chunks = [p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p and p.get("text")]

        if fn_calls:
            tool_calls_payload = []
            last_tool_calls = []
            for fc in fn_calls:
                synth_counter += 1
                tc_id = str(fc.get("id") or f"call_backup_{synth_counter}")
                name = str(fc.get("name") or "")
                args = fc.get("args") or {}
                tool_calls_payload.append(
                    {
                        "id": tc_id,
                        "type": "function",
                        "function": {
                            "name": name,
                            "arguments": json.dumps(args, ensure_ascii=False),
                        },
                    }
                )
                last_tool_calls.append((tc_id, name))
            messages.append(
                {
                    "role": "assistant",
                    "content": "\n".join(text_chunks) if text_chunks else None,
                    "tool_calls": tool_calls_payload,
                }
            )
            continue

        if fn_resps:
            for idx, fr in enumerate(fn_resps):
                name = str(fr.get("name") or "")
                matched_id = ""
                if idx < len(last_tool_calls) and last_tool_calls[idx][1] == name:
                    matched_id = last_tool_calls[idx][0]
                else:
                    for cid, cname in last_tool_calls:
                        if cname == name:
                            matched_id = cid
                            break
                if not matched_id:
                    synth_counter += 1
                    matched_id = f"call_backup_{synth_counter}"
                resp_obj = fr.get("response", fr)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": matched_id,
                        "content": json.dumps(resp_obj, ensure_ascii=False),
                    }
                )
            continue

        content_str = "\n".join(text_chunks).strip()
        if content_str:
            messages.append({"role": role, "content": content_str})

    return messages


def gemini_to_openai_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    if not tools:
        return None
    out = []
    for t in tools:
        out.append(
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("parameters", {"type": "object", "properties": {}}),
                },
            }
        )
    return out


async def call_openai_chat_completions(
    *,
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    contents: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.2,
    json_mode: bool = False,
) -> dict[str, Any]:
    """Call /v1/chat/completions and return normalized parts/text/function_calls/usage."""
    url = f"{base_url.rstrip('/')}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model,
        "messages": gemini_to_openai_messages(system_prompt, contents),
        "temperature": temperature,
    }
    oai_tools = gemini_to_openai_tools(tools)
    if oai_tools:
        payload["tools"] = oai_tools
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    resp = await client.post(url, headers=headers, json=payload)
    if resp.status_code >= 400 and json_mode and "response_format" in payload:
        payload.pop("response_format", None)
        resp = await client.post(url, headers=headers, json=payload)
    resp.raise_for_status()

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("Backup OpenAI gateway returned no choices")

    msg = choices[0].get("message") or {}
    raw_content = _THINK_BLOCK_RE.sub("", str(msg.get("content") or "")).strip()
    raw_tcs = msg.get("tool_calls") or []

    parts: list[dict[str, Any]] = []
    fn_calls: list[dict[str, Any]] = []
    if raw_content:
        parts.append({"text": raw_content})

    for idx, tc in enumerate(raw_tcs):
        fn = tc.get("function") or {}
        name = str(fn.get("name") or "").strip()
        raw_args = fn.get("arguments")
        if isinstance(raw_args, dict):
            parsed_args = raw_args
        elif isinstance(raw_args, str) and raw_args.strip():
            try:
                parsed_args = json.loads(raw_args)
            except Exception:
                parsed_args = {}
        else:
            parsed_args = {}
        fc_obj = {
            "id": str(tc.get("id") or f"call_backup_{idx + 1}"),
            "name": name,
            "args": parsed_args if isinstance(parsed_args, dict) else {},
        }
        fn_calls.append(fc_obj)
        parts.append({"functionCall": fc_obj})

    usage = data.get("usage") or {}
    return {
        "parts": parts,
        "text": raw_content,
        "function_calls": fn_calls,
        "input_tokens": int(usage.get("prompt_tokens", 0) or 0),
        "output_tokens": int(usage.get("completion_tokens", 0) or 0),
        "model": str(data.get("model") or model),
    }
