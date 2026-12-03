"""FastAPI wrapper for TerminalLLM supporting runtime-selectable Gemini patterns."""
from __future__ import annotations

from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys
import time
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Response

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from shared.auth import make_bearer_verifier  # noqa: E402
from shared.logging_utils import configure_logging, request_id_var  # noqa: E402
from shared.metrics import collect_system_metrics  # noqa: E402
from shared.schemas import EmployeeLoginRequest  # noqa: E402

from .config import LLMConfig  # noqa: E402
from .gateway import GeminiGateway, GeminiGatewayError  # noqa: E402
from .hr_db import get_hr_db, normalize_employee_id  # noqa: E402
from .registry import PatternRegistry, build_default_pattern_registry  # noqa: E402
from .schemas import HealthResponse, LLMChatRequest, LLMChatResponse, ModelInfo, TokenUsage  # noqa: E402
from .tools.base import ToolRegistry, build_default_registry  # noqa: E402
from .tools.company_hr import active_employee_var  # noqa: E402


def create_app(
    config: LLMConfig | None = None,
    gateway: GeminiGateway | None = None,
    pattern_registry: PatternRegistry | None = None,
    tool_registry: ToolRegistry | None = None,
) -> FastAPI:
    cfg = config or LLMConfig.from_env()
    logger = configure_logging("llm", cfg.log_level)
    started_at = time.monotonic()
    verify_token = make_bearer_verifier(cfg.api_token)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.config = cfg
        app.state.gateway = gateway or GeminiGateway(cfg)
        app.state.patterns = pattern_registry or build_default_pattern_registry()
        app.state.tools = tool_registry or build_default_registry()
        app.state.hr_db = get_hr_db()
        yield
        if gateway is None:
            await app.state.gateway.aclose()

    app = FastAPI(title="TerminalLLM Service", version="2.0.0", lifespan=lifespan)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        ready = bool(app.state.config.gemini_api_key)
        return HealthResponse(
            status="ready" if ready else "degraded",
            service="llm",
            version="2.0.0",
            uptime_seconds=round(time.monotonic() - started_at, 2),
            model_info=ModelInfo(
                provider=app.state.config.provider,
                model=app.state.config.gemini_model,
                device="cloud",
                compute_type="api",
            ),
            system=collect_system_metrics(),
            dependencies={
                "gemini_api_key": "configured" if ready else "missing",
                "default_pattern": app.state.config.default_pattern,
                "patterns": ",".join(app.state.patterns.list_names()),
                "tools": ",".join(app.state.tools.list_names()),
            },
        )

    @app.get("/ready")
    def ready() -> dict:
        if not app.state.config.gemini_api_key:
            raise HTTPException(status_code=503, detail="GEMINI_API_KEY not configured")
        return {
            "status": "ready",
            "service": "llm",
            "default_pattern": app.state.config.default_pattern,
        }

    @app.get("/v1/hr/employees", dependencies=[Depends(verify_token)])
    def list_hr_employees() -> dict:
        if not cfg.api_token.strip():
            raise HTTPException(status_code=403, detail="Service token required for directory access")
        db = getattr(app.state, "hr_db", None) or get_hr_db()
        return {"default_employee_id": db.get_default_employee_id(), "employees": db.list_employees()}

    @app.get("/v1/hr/employees/{employee_id}", dependencies=[Depends(verify_token)])
    def get_hr_employee(employee_id: str) -> dict:
        if not cfg.api_token.strip():
            raise HTTPException(status_code=403, detail="Service token required for directory access")
        db = getattr(app.state, "hr_db", None) or get_hr_db()
        emp = db.get_employee(employee_id)
        if not emp:
            raise HTTPException(status_code=404, detail=f"Employee {employee_id} not found")
        return {"employee": emp, "calendar": db.get_employee_calendar(emp["employee_id"])}

    @app.post("/v1/hr/session", dependencies=[Depends(verify_token)])
    def create_employee_session(payload: EmployeeLoginRequest, response: Response) -> dict:
        token = app.state.hr_db.create_employee_session(payload.employee_id)
        if token is None:
            raise HTTPException(status_code=401, detail="Invalid employee code")
        response.headers["Cache-Control"] = "no-store"
        return {"token": token}

    def require_employee(x_employee_session: str | None = Header(default=None)) -> dict:
        employee = app.state.hr_db.get_session_employee(x_employee_session) if x_employee_session else None
        if employee is None:
            raise HTTPException(status_code=401, detail="Employee sign-in required")
        return employee

    @app.get("/v1/hr/session", dependencies=[Depends(verify_token)])
    def get_employee_session(response: Response, employee: dict = Depends(require_employee)) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return {
            field: employee[field]
            for field in ("employee_id", "full_name", "department", "role", "manager_name", "remaining_leave_days")
        }

    @app.delete("/v1/hr/session", status_code=204, dependencies=[Depends(verify_token)])
    def delete_employee_session(x_employee_session: str | None = Header(default=None)) -> None:
        if x_employee_session:
            app.state.hr_db.revoke_employee_session(x_employee_session)

    @app.post("/v1/chat", response_model=LLMChatResponse, dependencies=[Depends(verify_token)])
    async def chat(
        payload: LLMChatRequest,
        response: Response,
        x_request_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None),
        x_employee_session: str | None = Header(default=None),
    ) -> LLMChatResponse:
        req_id = (x_request_id or "").strip() or payload.request_id or str(uuid.uuid4())
        employee = require_employee(x_employee_session) if x_employee_session else None
        resolved_emp = employee["employee_id"] if employee else ""
        for claimed_id in (payload.employee_id, x_employee_id):
            if claimed_id and normalize_employee_id(claimed_id, fallback="") != resolved_emp:
                raise HTTPException(status_code=403, detail="Employee identity must match the signed-in employee")
        response.headers["X-Request-ID"] = req_id
        payload = payload.model_copy(update={"request_id": req_id, "employee_id": resolved_emp})

        token_ctx = request_id_var.set(req_id)
        emp_ctx = active_employee_var.set(resolved_emp)
        try:
            pattern_name = payload.pattern or app.state.config.default_pattern
            try:
                strategy = app.state.patterns.get(pattern_name)
            except KeyError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

            t0 = time.perf_counter()
            try:
                result = await strategy.execute(payload, app.state.gateway, app.state.tools)
                logger.info(
                    "llm chat pattern=%s route=%s emp=%s tools=%d ms=%.2f",
                    result.pattern,
                    result.route,
                    resolved_emp,
                    len(result.tool_calls),
                    result.processing_time_ms or 0.0,
                )
                return result
            except GeminiGatewayError as exc:
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                logger.error("gemini gateway failure code=%s detail=%s", exc.code, str(exc))
                return LLMChatResponse(
                    request_id=req_id,
                    session_id=payload.session_id,
                    status="error",
                    language=payload.language,
                    pattern=pattern_name,  # type: ignore[arg-type]
                    route=None,
                    text="خطا در ارتباط با سرویس مدل زبانی رخ داد.",
                    spoken_text="خطا در ارتباط با سرویس مدل زبانی رخ داد.",
                    requires_confirmation=False,
                    tool_calls=[],
                    warnings=[exc.code],
                    error_code=exc.code,
                    usage=TokenUsage(input_tokens=0, output_tokens=0, api_calls=0),
                    processing_time_ms=elapsed_ms,
                    model_info=ModelInfo(
                        provider=app.state.config.provider,
                        model=app.state.config.gemini_model,
                    ),
                )
        finally:
            active_employee_var.reset(emp_ctx)
            request_id_var.reset(token_ctx)

    return app


app = create_app()
