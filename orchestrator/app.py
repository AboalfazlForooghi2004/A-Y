"""Centralized Orchestrator FastAPI application (Port 8000)."""
from __future__ import annotations

import base64
from contextlib import asynccontextmanager
from pathlib import Path
import sys
import time
import uuid

from fastapi import FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from shared.logging_utils import configure_logging, request_id_var  # noqa: E402
from shared.metrics import collect_system_metrics  # noqa: E402
from shared.schemas import HealthResponse, LLMPattern  # noqa: E402

from .clients import DownstreamError, ServiceClients  # noqa: E402
from .config import OrchestratorConfig  # noqa: E402
from .decision import evaluate_stt_result  # noqa: E402
from .store import AudioCache, SessionStore  # noqa: E402

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_MAX_AUDIO_BYTES = 20 * 1024 * 1024


def create_app(
    config: OrchestratorConfig | None = None,
    clients: ServiceClients | None = None,
    store: SessionStore | None = None,
) -> FastAPI:
    cfg = config or OrchestratorConfig.from_env()
    logger = configure_logging("orchestrator", cfg.log_level)
    started_at = time.monotonic()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.config = cfg
        app.state.clients = clients or ServiceClients(cfg)
        app.state.store = store or SessionStore(
            cfg.session_db_path,
            max_history_turns=cfg.session_max_history_turns,
            ttl_seconds=cfg.session_ttl_seconds,
        )
        app.state.audio_cache = AudioCache(ttl_seconds=cfg.audio_cache_ttl_seconds)
        yield
        if clients is None:
            await app.state.clients.aclose()
        if store is None:
            app.state.store.close()

    app = FastAPI(title="Voice AI Orchestrator", version="2.0.0", lifespan=lifespan)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ready",
            service="orchestrator",
            version="2.0.0",
            uptime_seconds=round(time.monotonic() - started_at, 2),
            model_info=None,
            system=collect_system_metrics(),
            dependencies={
                "stt_url": app.state.config.stt_url,
                "llm_url": app.state.config.llm_url,
                "tts_url": app.state.config.tts_url,
                "tts_fallback_enabled": str(app.state.config.tts_fallback_enabled).lower(),
            },
        )

    @app.get("/ready")
    async def ready() -> dict:
        services = await app.state.clients.check_all_health()
        stt_ok = services.get("stt", {}).get("status") == "ready"
        llm_ok = services.get("llm", {}).get("status") == "ready"
        if not (stt_ok and llm_ok):
            raise HTTPException(status_code=503, detail={"status": "not_ready", "services": services})
        return {"status": "ready", "services": services}

    @app.get("/v1/services/health")
    async def services_health() -> dict:
        services = await app.state.clients.check_all_health()
        return {
            "orchestrator": {"status": "ready", "system": collect_system_metrics().model_dump()},
            "services": services,
        }

    @app.get("/v1/sessions/{session_id}")
    def get_session(session_id: str) -> dict:
        return app.state.store.get_session_summary(session_id)

    @app.get("/v1/audio/{audio_id}")
    def get_audio(audio_id: str) -> Response:
        clean_id = audio_id.removesuffix(".wav")
        wav_bytes = app.state.audio_cache.get(clean_id)
        if not wav_bytes:
            raise HTTPException(status_code=404, detail="Audio not found or expired")
        return Response(content=wav_bytes, media_type="audio/wav")

    @app.post("/v1/voice/turn")
    async def voice_turn(
        response: Response,
        file: UploadFile = File(...),
        session_id: str | None = Form(default=None),
        pattern: LLMPattern | None = Form(default=None),
        source: str = Form(default="audio_file"),
        include_audio_base64: bool = Form(default=False),
        x_request_id: str | None = Header(default=None),
        x_idempotency_key: str | None = Header(default=None),
    ) -> dict:
        req_id = (x_request_id or "").strip() or str(uuid.uuid4())
        sess_id = (session_id or "").strip() or f"sess-{uuid.uuid4().hex[:12]}"
        chosen_pattern: str = pattern or app.state.config.default_llm_pattern
        response.headers["X-Request-ID"] = req_id

        tok = request_id_var.set(req_id)
        e2e_start = time.perf_counter()
        try:
            # Check idempotency cache first
            if x_idempotency_key:
                cached = app.state.store.get_idempotent_response(x_idempotency_key.strip())
                if cached is not None:
                    return {**cached, "idempotent_replay": True}

            file_bytes = await file.read()
            if not file_bytes:
                raise HTTPException(status_code=422, detail="Empty audio file")
            if len(file_bytes) > _MAX_AUDIO_BYTES:
                raise HTTPException(status_code=413, detail="Audio exceeds 20 MiB")

            # 1. STT
            t_stt0 = time.perf_counter()
            try:
                stt_res = await app.state.clients.transcribe(
                    file_bytes=file_bytes,
                    filename=file.filename or "audio.wav",
                    content_type=file.content_type or "audio/wav",
                    request_id=req_id,
                )
            except DownstreamError as exc:
                if exc.status_code in (413, 422):
                    raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
                raise HTTPException(status_code=exc.status_code, detail={"error_code": exc.code, "message": str(exc)}) from exc
            stt_ms = round((time.perf_counter() - t_stt0) * 1000.0, 2)

            # 2. Decision Layer on STT output
            decision = evaluate_stt_result(stt_res)
            warnings: list[str] = list(stt_res.get("warnings") or [])

            if decision.action in ("re_record", "clarify_stt"):
                prompt_text = decision.clarification_prompt or ""
                t_tts0 = time.perf_counter()
                tts_data, used_tts_fb, tts_warn = await app.state.clients.synthesize_with_fallback(
                    text=prompt_text,
                    request_id=req_id,
                )
                tts_ms = round((time.perf_counter() - t_tts0) * 1000.0, 2) if tts_data else 0.0
                if tts_warn:
                    warnings.append(tts_warn)
                tts_block = _package_tts(app.state.audio_cache, req_id, tts_data, include_audio_base64)
                e2e_ms = round((time.perf_counter() - e2e_start) * 1000.0, 2)
                status_val = "no_speech" if decision.action == "re_record" else "clarification_required"
                out = {
                    "request_id": req_id,
                    "session_id": sess_id,
                    "status": status_val,
                    "degraded_mode": tts_data is None,
                    "language": "fa",
                    "decision": {
                        "action": decision.action,
                        "reason": decision.reason,
                        "used_fallback": {"tts": used_tts_fb},
                    },
                    "stt": _compact_stt(stt_res),
                    "llm": None,
                    "tts": tts_block,
                    "clarification_text": prompt_text,
                    "warnings": warnings,
                    "error_code": None,
                    "timing_ms": {
                        "stt": stt_ms,
                        "llm": 0.0,
                        "tts": tts_ms,
                        "orchestrator_overhead": round(max(0.0, e2e_ms - stt_ms - tts_ms), 2),
                        "end_to_end": e2e_ms,
                    },
                }
                return out

            # 3. LLM (honors user's selected pattern + preserves pattern-agnostic session history)
            history = app.state.store.get_history(sess_id)
            llm_req = {
                "request_id": req_id,
                "session_id": sess_id,
                "text": stt_res["text"],
                "language": stt_res.get("language", "fa"),
                "pattern": chosen_pattern,
                "stt_metadata": {
                    "validation_status": stt_res.get("validation_status", "no_warning"),
                    "warnings": stt_res.get("warnings", []),
                    "low_confidence_words": stt_res.get("low_confidence_words", []),
                    "ambiguous_numbers": stt_res.get("ambiguous_numbers", []),
                },
                "history": history,
            }

            t_llm0 = time.perf_counter()
            try:
                llm_res = await app.state.clients.chat(payload=llm_req, request_id=req_id)
            except DownstreamError as exc:
                e2e_ms = round((time.perf_counter() - e2e_start) * 1000.0, 2)
                return {
                    "request_id": req_id,
                    "session_id": sess_id,
                    "status": "error",
                    "degraded_mode": True,
                    "language": "fa",
                    "decision": {"action": "error", "reason": exc.code, "used_fallback": {"tts": False}},
                    "stt": _compact_stt(stt_res),
                    "llm": None,
                    "tts": {"status": "skipped", "audio_url": None},
                    "warnings": warnings + [exc.code],
                    "error_code": exc.code,
                    "timing_ms": {"stt": stt_ms, "llm": round((time.perf_counter() - t_llm0) * 1000.0, 2), "tts": 0.0, "end_to_end": e2e_ms},
                }
            llm_ms = round((time.perf_counter() - t_llm0) * 1000.0, 2)

            if llm_res.get("status") == "error":
                e2e_ms = round((time.perf_counter() - e2e_start) * 1000.0, 2)
                return {
                    "request_id": req_id,
                    "session_id": sess_id,
                    "status": "error",
                    "degraded_mode": True,
                    "language": "fa",
                    "decision": {"action": "error", "reason": llm_res.get("error_code") or "llm_error", "used_fallback": {"tts": False}},
                    "stt": _compact_stt(stt_res),
                    "llm": llm_res,
                    "tts": {"status": "skipped", "audio_url": None},
                    "warnings": warnings + list(llm_res.get("warnings") or []),
                    "error_code": llm_res.get("error_code"),
                    "timing_ms": {"stt": stt_ms, "llm": llm_ms, "tts": 0.0, "end_to_end": e2e_ms},
                }

            # Save conversation turn in SQLite Session Store
            app.state.store.append_turn(
                session_id=sess_id,
                request_id=req_id,
                user_text=stt_res["text"],
                assistant_text=llm_res["text"],
                pattern=llm_res.get("pattern", chosen_pattern),
                route=llm_res.get("route"),
                metadata={
                    "source": source,
                    "stt_validation": stt_res.get("validation_status"),
                    "tool_calls": llm_res.get("tool_calls", []),
                },
            )

            # 4. TTS (with Remote Fallback & Degraded Text-Only Mode)
            spoken = (llm_res.get("spoken_text") or llm_res.get("text") or "").strip()
            t_tts0 = time.perf_counter()
            tts_data, used_tts_fb, tts_warn = await app.state.clients.synthesize_with_fallback(
                text=spoken,
                request_id=req_id,
            )
            tts_ms = round((time.perf_counter() - t_tts0) * 1000.0, 2) if tts_data else round((time.perf_counter() - t_tts0) * 1000.0, 2)
            degraded = tts_data is None
            if tts_warn:
                warnings.append(tts_warn)
            if used_tts_fb:
                warnings.append("tts_fallback_used")

            tts_block = _package_tts(app.state.audio_cache, req_id, tts_data, include_audio_base64)
            e2e_ms = round((time.perf_counter() - e2e_start) * 1000.0, 2)
            overhead_ms = round(max(0.0, e2e_ms - stt_ms - llm_ms - tts_ms), 2)

            final_status = "partial_ok" if degraded else "ok"
            final_action = "degraded_text_only" if degraded else "proceed_to_llm"

            out = {
                "request_id": req_id,
                "session_id": sess_id,
                "status": final_status,
                "degraded_mode": degraded,
                "language": "fa",
                "decision": {
                    "action": final_action,
                    "reason": decision.reason,
                    "used_fallback": {"tts": used_tts_fb},
                },
                "stt": _compact_stt(stt_res),
                "llm": llm_res,
                "tts": tts_block,
                "warnings": warnings,
                "error_code": None,
                "timing_ms": {
                    "stt": stt_ms,
                    "llm": llm_ms,
                    "tts": tts_ms,
                    "orchestrator_overhead": overhead_ms,
                    "end_to_end": e2e_ms,
                },
            }
            app.state.store.save_request(
                request_id=req_id,
                session_id=sess_id,
                idempotency_key=x_idempotency_key.strip() if x_idempotency_key else None,
                pattern=llm_res.get("pattern", chosen_pattern),
                status=final_status,
                response_data=out,
            )
            logger.info(
                "voice_turn status=%s pattern=%s route=%s degraded=%s e2e_ms=%.2f",
                final_status,
                llm_res.get("pattern"),
                llm_res.get("route"),
                degraded,
                e2e_ms,
            )
            return out
        finally:
            await file.close()
            request_id_var.reset(tok)

    if _STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(str(_STATIC_DIR / "index.html"))

    return app


def _compact_stt(stt_res: dict) -> dict:
    return {
        "text": stt_res.get("text", ""),
        "raw_text": stt_res.get("raw_text", ""),
        "status": stt_res.get("status", "ok"),
        "validation_status": stt_res.get("validation_status", "no_warning"),
        "warnings": stt_res.get("warnings", []),
        "low_confidence_words": stt_res.get("low_confidence_words", []),
        "ambiguous_numbers": stt_res.get("ambiguous_numbers", []),
        "audio_seconds": stt_res.get("audio_seconds", 0.0),
        "timing": stt_res.get("timing", {}),
        "model_info": stt_res.get("model_info") or {
            "provider": "faster-whisper",
            "model": stt_res.get("model"),
            "device": stt_res.get("device"),
            "compute_type": stt_res.get("compute_type"),
        },
    }


def _package_tts(cache: AudioCache, req_id: str, tts_data: dict | None, include_b64: bool) -> dict:
    if not tts_data or not tts_data.get("wav_bytes"):
        return {
            "status": "unavailable",
            "audio_url": None,
            "audio_format": None,
            "audio_base64": None,
            "duration_seconds": None,
            "processing_time_ms": None,
            "model_info": None,
        }
    wav_bytes: bytes = tts_data["wav_bytes"]
    cache.put(req_id, wav_bytes)
    return {
        "status": "ok",
        "audio_url": f"/v1/audio/{req_id}.wav",
        "audio_format": "audio/wav",
        "audio_base64": base64.b64encode(wav_bytes).decode("ascii") if include_b64 else None,
        "duration_seconds": tts_data.get("duration_seconds"),
        "processing_time_ms": tts_data.get("processing_time_ms"),
        "model_info": tts_data.get("model_info"),
    }


app = create_app()
