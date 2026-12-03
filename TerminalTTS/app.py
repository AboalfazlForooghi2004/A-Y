"""Standalone FastAPI server for TerminalTTS (Local Mode 1 or Remote Mode 2)."""
from __future__ import annotations

import base64
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import hmac
import json
import logging
import os
import time
from typing import Literal
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

try:
    from .config import TTSConfig
    from .engine import BaseTTSEngine, KNOWN_PIPER_VOICES, VOICE_ALIASES, create_tts_engine, resolve_voice_name
    from .normalizer import normalize_for_speech
except ImportError:
    from config import TTSConfig
    from engine import BaseTTSEngine, KNOWN_PIPER_VOICES, VOICE_ALIASES, create_tts_engine, resolve_voice_name
    from normalizer import normalize_for_speech

_req_id_ctx: ContextVar[str] = ContextVar("tts_request_id", default="-")


class _JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "service": "tts",
                "request_id": _req_id_ctx.get(),
                "message": record.getMessage(),
            },
            ensure_ascii=False,
        )


def _setup_logger(level: str) -> logging.Logger:
    root = logging.getLogger("tts")
    root.handlers.clear()
    h = logging.StreamHandler()
    h.setFormatter(_JSONFormatter())
    root.addHandler(h)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    return root


class TTSSynthesizeRequest(BaseModel):
    request_id: str = ""
    text: str = Field(..., min_length=1)
    language: str = "fa"
    voice: str | None = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    response_format: Literal["wav", "json_base64"] = "wav"


def _system_metrics() -> dict:
    if psutil is None:
        return {}
    vm = psutil.virtual_memory()
    proc = psutil.Process(os.getpid())
    return {
        "cpu_percent": round(float(psutil.cpu_percent(interval=None)), 2),
        "ram_used_mb": round((vm.total - vm.available) / (1024 * 1024), 2),
        "ram_total_mb": round(vm.total / (1024 * 1024), 2),
        "process_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
    }


def create_app(engine: BaseTTSEngine | None = None, config: TTSConfig | None = None) -> FastAPI:
    cfg = config or TTSConfig.from_env()
    logger = _setup_logger(cfg.log_level)
    started_at = time.monotonic()

    def verify_token(authorization: str | None = Header(default=None)) -> None:
        token = cfg.api_token
        if not token:
            return
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing Bearer token")
        if not hmac.compare_digest(authorization[7:].strip(), token):
            raise HTTPException(status_code=403, detail="Invalid service token")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.config = cfg
        app.state.engine = engine
        app.state.load_error = None
        if app.state.engine is None:
            try:
                t0 = time.perf_counter()
                app.state.engine = create_tts_engine(cfg)
                logger.info("Loaded TTS engine=%s voice=%s in %.2fs", cfg.engine, cfg.voice, time.perf_counter() - t0)
            except Exception as exc:
                app.state.load_error = str(exc)
                logger.error("Failed to initialize TTS engine: %s", exc)
        yield

    app = FastAPI(title="TerminalTTS Service", version="2.0.0", lifespan=lifespan)

    @app.get("/health")
    def health():
        eng: BaseTTSEngine | None = getattr(app.state, "engine", None)
        is_ready = eng is not None and eng.is_ready()
        return {
            "status": "ready" if is_ready else "not_ready",
            "service": "tts",
            "version": "2.0.0",
            "uptime_seconds": round(time.monotonic() - started_at, 2),
            "model_info": {
                "provider": eng.provider if eng else cfg.engine,
                "model": eng.model_name if eng else cfg.voice,
                "device": eng.device if eng else "cpu",
                "compute_type": eng.compute_type if eng else "onnx",
            },
            "system": _system_metrics(),
            "dependencies": {
                "engine": "ok" if is_ready else f"error: {getattr(app.state, 'load_error', 'uninitialized')}",
            },
        }

    @app.get("/ready")
    def ready():
        eng: BaseTTSEngine | None = getattr(app.state, "engine", None)
        if eng is None or not eng.is_ready():
            raise HTTPException(status_code=503, detail="TTS engine not ready")
        return {"status": "ready", "service": "tts", "model": eng.model_name}

    @app.post("/v1/synthesize", dependencies=[Depends(verify_token)])
    async def synthesize(
        payload: TTSSynthesizeRequest,
        request: Request,
        x_request_id: str | None = Header(default=None),
    ):
        req_id = (x_request_id or "").strip() or payload.request_id or str(uuid.uuid4())
        tok = _req_id_ctx.set(req_id)
        try:
            eng: BaseTTSEngine | None = getattr(app.state, "engine", None)
            if eng is None or not eng.is_ready():
                raise HTTPException(status_code=503, detail="TTS engine not ready")

            normalized = normalize_for_speech(payload.text)
            if not normalized:
                raise HTTPException(status_code=422, detail="Text contains no speakable content")

            t0 = time.perf_counter()
            resolved_voice = resolve_voice_name(payload.voice, eng.model_name)
            wav_bytes, duration_sec = await run_in_threadpool(
                eng.synthesize_wav, normalized, payload.speed or cfg.speed, payload.voice
            )
            proc_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.info("synthesized voice=%s chars=%d duration_s=%.2f ms=%.2f", resolved_voice, len(normalized), duration_sec, proc_ms)

            accept = request.headers.get("accept", "").lower()
            want_json = payload.response_format == "json_base64" or (
                "application/json" in accept and "audio/wav" not in accept
            )
            if want_json:
                return Response(
                    content=json.dumps(
                        {
                            "request_id": req_id,
                            "status": "ok",
                            "language": payload.language,
                            "audio_base64": base64.b64encode(wav_bytes).decode("ascii"),
                            "audio_format": "audio/wav",
                            "duration_seconds": duration_sec,
                            "normalized_text": normalized,
                            "processing_time_ms": proc_ms,
                            "model_info": {
                                "provider": eng.provider,
                                "model": resolved_voice,
                                "device": eng.device,
                                "compute_type": eng.compute_type,
                            },
                        },
                        ensure_ascii=False,
                    ),
                    media_type="application/json",
                    headers={"X-Request-ID": req_id},
                )

            return Response(
                content=wav_bytes,
                media_type="audio/wav",
                headers={
                    "X-Request-ID": req_id,
                    "X-Processing-Time-Ms": str(proc_ms),
                    "X-Audio-Duration-Ms": str(round(duration_sec * 1000.0, 2)),
                    "X-TTS-Provider": eng.provider,
                    "X-TTS-Model": resolved_voice,
                },
            )
        finally:
            _req_id_ctx.reset(tok)

    return app


app = create_app()
