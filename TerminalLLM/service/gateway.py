"""Shared async Gemini REST gateway with bounded exponential backoff."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import random
from typing import Any

import httpx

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
        if not self.config.gemini_api_key:
            raise GeminiGatewayError("MISSING_API_KEY", "GEMINI_API_KEY is not configured")

        url = f"{self.BASE_URL}/{self.config.gemini_model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.config.gemini_api_key,
        }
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

        max_attempts = max(1, self.config.max_retries + 1)
        last_exc: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                resp = await self._client.post(url, headers=headers, json=payload)
                if resp.status_code in self.RETRYABLE_STATUS:
                    if attempt < max_attempts:
                        retry_after = resp.headers.get("Retry-After")
                        if retry_after and retry_after.replace(".", "", 1).isdigit():
                            delay = min(float(retry_after), 10.0)
                        else:
                            delay = min(1.0 * (2 ** (attempt - 1)), 8.0) + random.uniform(0.0, 0.35)
                        logger.warning(
                            "Gemini transient status=%s attempt=%d/%d retrying_in=%.2fs",
                            resp.status_code,
                            attempt,
                            max_attempts,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue
                    code = "GEMINI_RATE_LIMITED" if resp.status_code == 429 else "GEMINI_UPSTREAM_ERROR"
                    raise GeminiGatewayError(
                        code,
                        f"Gemini HTTP {resp.status_code}",
                        status_code=resp.status_code,
                    )

                if resp.status_code >= 400:
                    raise GeminiGatewayError(
                        "GEMINI_BAD_REQUEST",
                        f"Gemini HTTP {resp.status_code}: {resp.text[:200]}",
                        status_code=resp.status_code,
                    )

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
                last_exc = exc
                if attempt < max_attempts:
                    await asyncio.sleep(min(1.0 * attempt, 4.0))
                    continue
                raise GeminiGatewayError("GEMINI_TIMEOUT", "Gemini request timed out") from exc
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < max_attempts:
                    await asyncio.sleep(min(1.0 * attempt, 4.0))
                    continue
                raise GeminiGatewayError("GEMINI_NETWORK_ERROR", f"Network error: {type(exc).__name__}") from exc

        raise GeminiGatewayError("GEMINI_UNKNOWN_ERROR", str(last_exc or "Unknown Gemini error"))
