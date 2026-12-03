"""Async HTTPX service clients for STT, LLM, and Local/Remote TTS with Fallback."""
from __future__ import annotations

import asyncio
import base64
import logging
from typing import Any

import httpx

from .config import OrchestratorConfig

logger = logging.getLogger("orchestrator.clients")


class DownstreamError(RuntimeError):
    def __init__(self, service: str, code: str, message: str, status_code: int = 502):
        super().__init__(message)
        self.service = service
        self.code = code
        self.status_code = status_code


class ServiceClients:
    def __init__(self, config: OrchestratorConfig, client: httpx.AsyncClient | None = None):
        self.config = config
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    @staticmethod
    def _headers(request_id: str, token: str) -> dict[str, str]:
        h = {"X-Request-ID": request_id}
        if token:
            h["Authorization"] = f"Bearer {token}"
        return h

    async def transcribe(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        request_id: str,
    ) -> dict[str, Any]:
        url = f"{self.config.stt_url}/v1/transcribe"
        headers = self._headers(request_id, self.config.stt_api_token)
        timeout = httpx.Timeout(self.config.stt_timeout_seconds, connect=5.0)
        for attempt in range(2):
            try:
                resp = await self._client.post(
                    url,
                    files={"file": (filename, file_bytes, content_type)},
                    headers=headers,
                    timeout=timeout,
                )
                if resp.status_code in (413, 422):
                    detail = resp.json().get("detail", "Invalid audio") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
                    raise DownstreamError("stt", "INVALID_AUDIO", str(detail), status_code=resp.status_code)
                if resp.status_code >= 500:
                    raise DownstreamError("stt", "STT_SERVER_ERROR", f"STT HTTP {resp.status_code}", status_code=502)
                resp.raise_for_status()
                return resp.json()
            except DownstreamError:
                raise
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                if attempt == 0 and isinstance(exc, httpx.ConnectError):
                    await asyncio.sleep(0.2)
                    continue
                raise DownstreamError("stt", "STT_UNAVAILABLE", f"STT unavailable: {type(exc).__name__}", status_code=503) from exc
            except httpx.HTTPError as exc:
                raise DownstreamError("stt", "STT_HTTP_ERROR", str(exc), status_code=502) from exc
        raise DownstreamError("stt", "STT_UNAVAILABLE", "STT unavailable", status_code=503)

    async def employee_session(
        self, method: str, *, token: str | None = None, employee_id: str | None = None
    ) -> dict[str, Any]:
        headers = self._headers("", self.config.llm_api_token)
        if token:
            headers["X-Employee-Session"] = token
        try:
            resp = await self._client.request(
                method,
                f"{self.config.llm_url}/v1/hr/session",
                headers=headers,
                json={"employee_id": employee_id} if employee_id is not None else None,
                timeout=5.0,
            )
            if resp.status_code == 401:
                # With a service token configured, a missing/invalid bearer token is a deployment error.
                detail = resp.json().get("detail")
                if detail in ("Invalid employee code", "Employee sign-in required"):
                    raise DownstreamError("llm", "EMPLOYEE_SIGN_IN_REQUIRED", str(detail), status_code=401)
            resp.raise_for_status()
            return {} if resp.status_code == 204 else resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise DownstreamError("llm", "HR_UNAVAILABLE", "Employee service unavailable", status_code=503) from exc

    async def chat(
        self, *, payload: dict[str, Any], request_id: str, employee_session: str | None = None
    ) -> dict[str, Any]:
        url = f"{self.config.llm_url}/v1/chat"
        headers = self._headers(request_id, self.config.llm_api_token)
        if employee_session:
            headers["X-Employee-Session"] = employee_session
        timeout = httpx.Timeout(self.config.llm_timeout_seconds, connect=5.0)
        try:
            resp = await self._client.post(url, json=payload, headers=headers, timeout=timeout)
            if resp.status_code == 422:
                raise DownstreamError("llm", "LLM_VALIDATION_ERROR", resp.text, status_code=422)
            if resp.status_code >= 500:
                raise DownstreamError("llm", "LLM_SERVER_ERROR", f"LLM HTTP {resp.status_code}", status_code=502)
            resp.raise_for_status()
            return resp.json()
        except DownstreamError:
            raise
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise DownstreamError("llm", "LLM_UNAVAILABLE", f"LLM unavailable: {type(exc).__name__}", status_code=503) from exc
        except httpx.HTTPError as exc:
            raise DownstreamError("llm", "LLM_HTTP_ERROR", str(exc), status_code=502) from exc

    async def _call_tts_once(self, base_url: str, text: str, request_id: str, voice: str | None = None) -> dict[str, Any]:
        url = f"{base_url}/v1/synthesize"
        headers = self._headers(request_id, self.config.tts_api_token)
        headers["Accept"] = "audio/wav"
        timeout = httpx.Timeout(self.config.tts_timeout_seconds, connect=4.0)
        body: dict[str, Any] = {
            "request_id": request_id,
            "text": text,
            "language": "fa",
            "response_format": "wav",
        }
        if voice:
            body["voice"] = voice
        resp = await self._client.post(
            url,
            json=body,
            headers=headers,
            timeout=timeout,
        )
        resp.raise_for_status()
        ctype = resp.headers.get("content-type", "").lower()
        if "application/json" in ctype:
            data = resp.json()
            b64 = data.get("audio_base64") or ""
            wav_bytes = base64.b64decode(b64) if b64 else b""
            return {
                "wav_bytes": wav_bytes,
                "duration_seconds": data.get("duration_seconds", 0.0),
                "processing_time_ms": data.get("processing_time_ms", 0.0),
                "model_info": data.get("model_info"),
            }
        dur_ms = float(resp.headers.get("x-audio-duration-ms", "0") or 0)
        proc_ms = float(resp.headers.get("x-processing-time-ms", "0") or 0)
        return {
            "wav_bytes": resp.content,
            "duration_seconds": round(dur_ms / 1000.0, 3),
            "processing_time_ms": proc_ms,
            "model_info": {
                "provider": resp.headers.get("x-tts-provider", "piper"),
                "model": resp.headers.get("x-tts-model", "unknown"),
                "device": "cpu",
                "compute_type": "onnx",
            },
        }

    async def synthesize_with_fallback(
        self,
        *,
        text: str,
        request_id: str,
        voice: str | None = None,
    ) -> tuple[dict[str, Any] | None, bool, str | None]:
        """Try primary TTS_URL; on failure try optional TTS_FALLBACK_URL; else return degraded None."""
        try:
            res = await self._call_tts_once(self.config.tts_url, text, request_id, voice=voice)
            return res, False, None
        except Exception as primary_exc:
            logger.warning("Primary TTS failed (%s): %s", self.config.tts_url, type(primary_exc).__name__)
            if self.config.tts_fallback_enabled and self.config.tts_fallback_url and self.config.tts_fallback_url != self.config.tts_url:
                try:
                    res = await self._call_tts_once(self.config.tts_fallback_url, text, request_id, voice=voice)
                    return res, True, None
                except Exception as fb_exc:
                    logger.warning("Fallback TTS failed (%s): %s", self.config.tts_fallback_url, type(fb_exc).__name__)
            return None, False, f"tts_unavailable:{type(primary_exc).__name__}"

    async def _probe_health(self, name: str, base_url: str) -> tuple[str, dict[str, Any]]:
        try:
            resp = await self._client.get(f"{base_url}/health", timeout=httpx.Timeout(3.0, connect=1.5))
            if resp.status_code == 200:
                data = resp.json()
                data["url"] = base_url
                return name, data
            return name, {"status": "degraded", "http_status": resp.status_code, "url": base_url}
        except Exception as exc:
            return name, {"status": "unreachable", "error": type(exc).__name__, "url": base_url}

    async def check_all_health(self) -> dict[str, Any]:
        probes = [
            self._probe_health("stt", self.config.stt_url),
            self._probe_health("llm", self.config.llm_url),
            self._probe_health("tts", self.config.tts_url),
        ]
        if self.config.tts_fallback_enabled and self.config.tts_fallback_url:
            probes.append(self._probe_health("tts_fallback", self.config.tts_fallback_url))
        results = await asyncio.gather(*probes)
        return dict(results)
