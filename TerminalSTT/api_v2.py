"""FastAPI adapter for Reliable Persian STT V2. Preserves stt_v2.py core."""
from contextlib import asynccontextmanager
import hmac
import logging
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import uuid

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from stt_v2 import MAX_BYTES, configured_service

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

try:
    from dotenv import load_dotenv  # type: ignore
    load_dotenv(_ROOT_DIR / ".env", override=False)
except ImportError:
    pass

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

try:
    from shared.logging_utils import configure_logging, request_id_var
    logger = configure_logging("stt", os.getenv("LOG_LEVEL", "INFO"))
except ImportError:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("stt")
    request_id_var = None


def _ensure_ffmpeg_on_path() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore
        exe = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if exe.is_file():
            # Create a local shim named ffmpeg(.exe) inside venv/temp bin if needed
            shim_dir = Path(sys.executable).resolve().parent
            shim_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
            shim = shim_dir / shim_name
            if not shim.exists():
                try:
                    shutil.copy2(exe, shim)
                except OSError:
                    pass
            if shim.exists():
                os.environ["PATH"] = f"{shim_dir}{os.pathsep}{os.environ.get('PATH', '')}"
                return str(shim)
    except Exception:
        pass
    return shutil.which("ffmpeg")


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


def _verify_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.getenv("STT_API_TOKEN", "").strip()
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    provided = authorization[7:].strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=403, detail="Invalid service token")


def create_app(service=None):
    started_at = time.monotonic()

    @asynccontextmanager
    async def lifespan(app):
        app.state.ffmpeg_path = _ensure_ffmpeg_on_path()
        app.state.service = service if service is not None else configured_service()
        yield

    app = FastAPI(title="Persian STT", version="2.0.0", lifespan=lifespan)

    @app.get("/health")
    def health():
        engine = app.state.service.engine
        ffmpeg_ok = "ok" if (getattr(app.state, "ffmpeg_path", None) or shutil.which("ffmpeg")) else "missing"
        return {
            "status": "ready",
            "service": "stt",
            "version": "2.0.0",
            "uptime_seconds": round(time.monotonic() - started_at, 2),
            "model": engine.model_id,
            "device": engine.device,
            "model_info": {
                "provider": getattr(engine, "provider", "faster-whisper"),
                "model": engine.model_id,
                "device": engine.device,
                "compute_type": getattr(engine, "compute_type", None),
            },
            "system": _system_metrics(),
            "dependencies": {"ffmpeg": ffmpeg_ok},
        }

    @app.get("/ready")
    def ready():
        svc = getattr(app.state, "service", None)
        if svc is None or getattr(svc, "engine", None) is None:
            raise HTTPException(status_code=503, detail="STT engine not loaded")
        return {"status": "ready", "service": "stt"}

    @app.post("/v1/transcribe", dependencies=[Depends(_verify_token)])
    async def transcribe(
        response: Response,
        file: UploadFile = File(...),
        debug: bool = Query(default=False),
        x_request_id: str | None = Header(default=None),
    ):
        request_id = (x_request_id or "").strip() or str(uuid.uuid4())
        response.headers["X-Request-ID"] = request_id
        token_ctx = request_id_var.set(request_id) if request_id_var is not None else None
        t0 = time.perf_counter()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "audio"
                size = 0
                with path.open("wb") as out:
                    while chunk := await file.read(1024 * 1024):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise HTTPException(413, "Audio exceeds 20 MiB")
                        out.write(chunk)
                try:
                    result = await run_in_threadpool(app.state.service.transcribe, path, debug=debug)
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from exc

                total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                engine = app.state.service.engine
                logger.info(
                    "transcribed audio status=%s validation=%s total_ms=%.2f",
                    result.get("status"),
                    result.get("validation_status"),
                    total_ms,
                )
                return {
                    "request_id": request_id,
                    **result,
                    "processing_time_ms": total_ms,
                    "model_info": {
                        "provider": getattr(engine, "provider", "faster-whisper"),
                        "model": engine.model_id,
                        "device": engine.device,
                        "compute_type": getattr(engine, "compute_type", None),
                    },
                }
        finally:
            await file.close()
            if token_ctx is not None and request_id_var is not None:
                request_id_var.reset(token_ctx)

    return app


app = create_app()
