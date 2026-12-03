"""Shared async Gemini REST gateway with bounded exponential backoff."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import random
from typing import Any

import httpx

from shared.gemini_keys import normalize_key_pool
from shared.openai_fallback import call_openai_chat_completions

from .config import LLMConfig

logger = logging.getLogger("llm.gateway")


class GeminiGatewayError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass
class GeminiResult:
    parts: list[dict[str, Any]]
    text: str
    function_calls: list[dict[str, Any]]
    input_tokens: int
    output_tokens: int
    model: str


class GeminiGateway:
    """Single shared Async Gemini client used by all LLM patterns."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
    RETRYABLE_STATUS = {429, 500, 502, 503, 504}

    def __init__(self, config: LLMConfig, client: httpx.AsyncClient | None = None):
        self.config = config
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(config.timeout_seconds, connect=min(10.0, config.timeout_seconds))
        )
        self._keys: tuple[str, ...] = normalize_key_pool(config.gemini_api_key, config.gemini_api_keys)
        self._active_key_idx: int = 0

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def generate(
        self,
        *,
        system_prompt: str,
        contents: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
        response_mime_type: str | None = None,
    ) -> GeminiResult:
        if self.config.provider.lower() != "gemini":
            raise GeminiGatewayError("UNSUPPORTED_PROVIDER", f"Unsupported provider: {self.config.provider}")
        keys = self._keys or normalize_key_pool(self.config.gemini_api_key, self.config.gemini_api_keys)
        has_backup = bool(self.config.backup_base_url and self.config.backup_api_key and self.config.backup_models)
        if not keys and not has_backup:
            raise GeminiGatewayError("MISSING_API_KEY", "GEMINI_API_KEY is not configured")

        if keys:
            url = f"{self.BASE_URL}/{self.config.gemini_model}:generateContent"
            gen_cfg: dict[str, Any] = {"temperature": temperature}
            if response_mime_type:
                gen_cfg["responseMimeType"] = response_mime_type

            payload: dict[str, Any] = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": gen_cfg,
            }
            if tools:
                payload["tools"] = [{"functionDeclarations": tools}]

            max_attempts = len(keys) if has_backup else max(len(keys), max(1, self.config.max_retries + 1))
            last_error: GeminiGatewayError | None = None
            start_idx = self._active_key_idx % len(keys)
            tried_indices: set[int] = set()

            for attempt in range(1, max_attempts + 1):
                key_idx = (start_idx + attempt - 1) % len(keys)
                api_key = keys[key_idx]
                tried_indices.add(key_idx)
                headers = {
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                }
                has_untried_backup = len(tried_indices) < len(keys)
                try:
                    resp = await self._client.post(url, headers=headers, json=payload)
                    if resp.status_code in self.RETRYABLE_STATUS or (
                        resp.status_code in (401, 403) and (has_untried_backup or has_backup)
                    ):
                        if attempt < max_attempts:
                            delay = 0.15 if has_untried_backup else (
                                min(1.0 * (2 ** max(0, attempt - len(keys))), 8.0) + random.uniform(0.0, 0.35)
                            )
                            logger.warning(
                                "Gemini key#%d returned status=%s attempt=%d/%d; failing over",
                                key_idx + 1,
                                resp.status_code,
                                attempt,
                                max_attempts,
                            )
                            await asyncio.sleep(delay)
                            continue
                        code = "GEMINI_RATE_LIMITED" if resp.status_code == 429 else "GEMINI_UPSTREAM_ERROR"
                        last_error = GeminiGatewayError(
                            code,
                            f"Gemini HTTP {resp.status_code}",
                            status_code=resp.status_code,
                        )
                        break

                    if resp.status_code >= 400:
                        raise GeminiGatewayError(
                            "GEMINI_BAD_REQUEST",
                            f"Gemini HTTP {resp.status_code}: {resp.text[:200]}",
                            status_code=resp.status_code,
                        )

                    self._active_key_idx = key_idx
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        raise GeminiGatewayError("GEMINI_EMPTY_RESPONSE", "Gemini returned no candidates")
                    parts = candidates[0].get("content", {}).get("parts", []) or []
                    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                    fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
                    usage = data.get("usageMetadata", {})
                    return GeminiResult(
                        parts=parts,
                        text=text,
                        function_calls=fn_calls,
                        input_tokens=int(usage.get("promptTokenCount", 0) or 0),
                        output_tokens=int(usage.get("candidatesTokenCount", 0) or 0),
                        model=self.config.gemini_model,
                    )
                except GeminiGatewayError:
                    raise
                except httpx.TimeoutException as exc:
                    if attempt < max_attempts:
                        await asyncio.sleep(0.15 if has_untried_backup else min(1.0 * attempt, 4.0))
                        continue
                    last_error = GeminiGatewayError("GEMINI_TIMEOUT", "Gemini request timed out")
                    last_error.__cause__ = exc
                    break
                except httpx.RequestError as exc:
                    if attempt < max_attempts:
                        await asyncio.sleep(0.15 if has_untried_backup else min(1.0 * attempt, 4.0))
                        continue
                    last_error = GeminiGatewayError("GEMINI_NETWORK_ERROR", f"Network error: {type(exc).__name__}")
                    last_error.__cause__ = exc
                    break
        else:
            last_error = GeminiGatewayError("MISSING_API_KEY", "GEMINI_API_KEY is not configured")

        if has_backup:
            for model in self.config.backup_models[:5]:
                try:
                    logger.warning("Failing over to backup LLM gateway model=%s", model)
                    b = await call_openai_chat_completions(
                        client=self._client,
                        base_url=self.config.backup_base_url,
                        api_key=self.config.backup_api_key,
                        model=model,
                        system_prompt=system_prompt,
                        contents=contents,
                        tools=tools,
                        temperature=temperature,
                        json_mode=(response_mime_type == "application/json"),
                    )
                    return GeminiResult(
                        parts=b["parts"],
                        text=b["text"],
                        function_calls=b["function_calls"],
                        input_tokens=b["input_tokens"],
                        output_tokens=b["output_tokens"],
                        model=b["model"],
                    )
                except Exception as exc:
                    logger.warning("Backup model %s failed (%s)", model, type(exc).__name__)
                    continue

        raise last_error or GeminiGatewayError("GEMINI_UNKNOWN_ERROR", "All LLM providers failed")
