"""FastAPI adapter. Run locally; do not expose without authentication/TLS."""
from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from stt import MAX_BYTES, configured_service


def create_app(service=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.service = service if service is not None else configured_service()
        yield

    app = FastAPI(title="Persian STT", version="1.0", lifespan=lifespan)

    @app.get("/health")
    def health():
        engine = app.state.service.engine
        return {"status": "ready", "model": engine.model_id, "device": engine.device}

    @app.post("/v1/transcribe")
    async def transcribe(file: UploadFile = File(...)):
        request_id = str(uuid.uuid4())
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
                    result = await run_in_threadpool(app.state.service.transcribe, path)
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from exc
                return {"request_id": request_id, **result}
        finally:
            await file.close()

    return app


app = create_app()
