import json
import io
from pathlib import Path
import tempfile
import wave

from fastapi.testclient import TestClient
import httpx

from orchestrator.app import create_app
from orchestrator.clients import ServiceClients
from orchestrator.config import OrchestratorConfig
from orchestrator.planner import OrchestratorPlanner
from orchestrator.store import SessionStore


def _dummy_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


def _build_orch(handler, tmp_dir: str, tts_fallback_enabled: bool = False):
    cfg = OrchestratorConfig(
        host="127.0.0.1",
        port=8000,
        log_level="WARNING",
        session_db_path=Path(tmp_dir) / "sessions.db",
        session_max_history_turns=5,
        session_ttl_seconds=3600,
        audio_cache_ttl_seconds=300,
        stt_url="http://stt.local:8001",
        llm_url="http://llm.local:8002",
        tts_url="http://tts-remote.lan:8003",
        tts_fallback_url="http://tts-local:8013",
        tts_fallback_enabled=tts_fallback_enabled,
        stt_timeout_seconds=10.0,
        llm_timeout_seconds=10.0,
        tts_timeout_seconds=5.0,
        stt_api_token="",
        llm_api_token="",
        tts_api_token="secret-tts",
        default_llm_pattern="single_call",
        gemini_api_key="fake-planner-key",
        gemini_model="gemini-test",
        default_tts_voice="male",
    )
    def handle_with_employee_session(request: httpx.Request) -> httpx.Response:
        if request.url.path != "/v1/hr/session":
            return handler(request)
        if request.method == "POST":
            employee = json.loads(request.content)["employee_id"]
            if employee not in ("1042", "1085"):
                return httpx.Response(401, json={"detail": "Invalid employee code"})
            return httpx.Response(200, json={"token": f"token-{employee}"})
        token = request.headers.get("X-Employee-Session", "")
        if token in ("token-1042", "token-1085"):
            return httpx.Response(200, json={"employee_id": token.removeprefix("token-")})
        return httpx.Response(401, json={"detail": "Employee sign-in required"})

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handle_with_employee_session))
    clients = ServiceClients(cfg, client=async_client)
    planner = OrchestratorPlanner(cfg, client=async_client)
    store = SessionStore(cfg.session_db_path)
    return create_app(config=cfg, clients=clients, store=store, planner=planner), store


def _sign_in(client, employee_id="1042"):
    response = client.post("/v1/employee/session", json={"employee_id": employee_id})
    assert response.status_code == 204
    assert "HttpOnly" in response.headers["Set-Cookie"]


def test_e2e_happy_path_and_request_id_propagation():
    seen_req_ids = []
    seen_tts_auth = []
    seen_tts_voices = []
    seen_llm_payloads = []
    wav_out = _dummy_wav_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "generativelanguage.googleapis.com":
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "fixed_text": "سه و نیم کیلومتر چند متر است؟",
                                                "pattern": "tool_agent",
                                                "reason": "unit conversion required",
                                            },
                                            ensure_ascii=False,
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        seen_req_ids.append(request.headers.get("x-request-id"))
        if request.url.host == "stt.local":
            return httpx.Response(
                200,
                json={
                    "request_id": request.headers["x-request-id"],
                    "text": "سه و نیم کیلو مت چند مت از",
                    "raw_text": "سه و نیم کیلو مت چند مت از",
                    "language": "fa",
                    "status": "ok",
                    "model": "small",
                    "device": "cpu",
                    "compute_type": "int8",
                    "audio_seconds": 2.0,
                    "validation_status": "needs_review",
                    "warnings": ["low_word_confidence"],
                    "low_confidence_words": [],
                    "ambiguous_numbers": [],
                    "max_token_run": 1,
                },
            )
        if request.url.host == "llm.local":
            req_json = json.loads(request.content.decode("utf-8"))
            seen_llm_payloads.append(req_json)
            return httpx.Response(
                200,
                json={
                    "request_id": request.headers["x-request-id"],
                    "session_id": "s-e2e",
                    "status": "ok",
                    "language": "fa",
                    "pattern": req_json["pattern"],
                    "route": None,
                    "text": "۳۵۰۰ متر است.",
                    "spoken_text": "۳۵۰۰ متر است.",
                    "requires_confirmation": False,
                    "tool_calls": [{"name": "unit_conversion", "arguments": {}, "result": {"result": 3500}, "duration_ms": 0.2, "success": True}],
                    "warnings": [],
                    "error_code": None,
                    "usage": {"input_tokens": 50, "output_tokens": 12, "api_calls": 2},
                    "processing_time_ms": 120.0,
                    "model_info": {"provider": "gemini", "model": "gemini-test"},
                },
            )
        if request.url.host == "tts-remote.lan":
            tts_req = json.loads(request.content.decode("utf-8"))
            seen_tts_voices.append(tts_req.get("voice"))
            seen_tts_auth.append(request.headers.get("authorization"))
            return httpx.Response(
                200,
                content=wav_out,
                headers={
                    "content-type": "audio/wav",
                    "x-audio-duration-ms": "1200",
                    "x-processing-time-ms": "85",
                },
            )
        return httpx.Response(404)

    with tempfile.TemporaryDirectory() as tmp:
        app, store = _build_orch(handler, tmp)
        try:
            with TestClient(app) as client:
                assert client.get("/v1/employee/session").status_code == 401
                assert client.post("/v1/employee/session", json={"employee_id": "0000"}).status_code == 401
                assert client.post("/v1/voice/turn", files={"file": ("q.wav", wav_out, "audio/wav")}).status_code == 401
                _sign_in(client)
                resp = client.post(
                    "/v1/voice/turn",
                    files={"file": ("q.wav", wav_out, "audio/wav")},
                    data={"session_id": "s-e2e", "pattern": "auto", "voice": "female", "employee_id": "1085"},
                    headers={"X-Request-ID": "req-trace-99", "X-Employee-ID": "1085", "X-Idempotency-Key": "retry"},
                )
                assert resp.status_code == 200
                body = resp.json()
                assert body["status"] == "ok"
                assert body["degraded_mode"] is False
                assert body["planner"]["fixed_text"] == "سه و نیم کیلومتر چند متر است؟"
                assert body["planner"]["recommended_pattern"] == "tool_agent"
                assert seen_llm_payloads[0]["text"] == "سه و نیم کیلومتر چند متر است؟"
                assert seen_llm_payloads[0]["pattern"] == "tool_agent"
                assert seen_llm_payloads[0]["employee_id"] == "1042"
                assert body["llm"]["pattern"] == "tool_agent"
                assert body["llm"]["text"] == "۳۵۰۰ متر است."
                assert seen_tts_voices == ["female"]
                assert body["tts"]["audio_url"] == "/v1/audio/req-trace-99.wav"
                assert all(rid == "req-trace-99" for rid in seen_req_ids)
                assert seen_tts_auth == ["Bearer secret-tts"]

                audio_resp = client.get(body["tts"]["audio_url"])
                assert audio_resp.status_code == 200
                assert audio_resp.headers["content-type"] == "audio/wav"

                ui_resp = client.get("/")
                assert ui_resp.status_code == 200
                assert "دستیار صوتی" in ui_resp.text
                assert "voiceSelect" in ui_resp.text

                admin_resp = client.get("/admin")
                assert admin_resp.status_code == 200
                assert "پنل فنی" in admin_resp.text

                traces_resp = client.get("/v1/admin/traces")
                assert traces_resp.status_code == 200
                traces = traces_resp.json()["traces"]
                assert len(traces) == 1
                assert traces[0]["request_id"] == "req-trace-99"
                assert [s["key"] for s in traces[0]["steps"]] == ["upload", "stt", "decision", "llm", "tts"]
                assert all(s["status"] in ("ok", "warn") for s in traces[0]["steps"])
                assert len(client.get("/v1/sessions/s-e2e").json()["messages"]) == 2
                _sign_in(client, "1085")
                assert client.get("/v1/employee/session").json()["employee_id"] == "1085"
                assert client.get("/v1/sessions/s-e2e").json()["messages"] == []
                assert client.get("/v1/admin/traces").json()["traces"] == []
                assert client.get(body["tts"]["audio_url"]).status_code == 404
                second = client.post(
                    "/v1/voice/turn",
                    files={"file": ("q.wav", wav_out, "audio/wav")},
                    data={"session_id": "s-e2e"},
                    headers={"X-Request-ID": "req-trace-99", "X-Idempotency-Key": "retry"},
                )
                assert second.status_code == 200 and not second.json().get("idempotent_replay")
                assert seen_llm_payloads[1]["employee_id"] == "1085"
                assert seen_llm_payloads[1]["history"] == []
        finally:
            store.close()


def test_remote_tts_unavailable_degrades_gracefully_and_uses_fallback():
    wav_out = _dummy_wav_bytes()

    def handler_no_fallback(request: httpx.Request) -> httpx.Response:
        if request.url.host == "stt.local":
            return httpx.Response(200, json={"text": "سلام", "raw_text": "سلام", "status": "ok", "validation_status": "no_warning", "warnings": []})
        if request.url.host == "llm.local":
            return httpx.Response(200, json={"request_id": "r", "session_id": "s", "status": "ok", "language": "fa", "pattern": "single_call", "route": None, "text": "سلام کاربر", "spoken_text": "سلام کاربر", "requires_confirmation": False, "tool_calls": [], "warnings": [], "error_code": None, "usage": {"input_tokens": 5, "output_tokens": 4, "api_calls": 1}, "processing_time_ms": 10.0, "model_info": {"provider": "gemini", "model": "g"}})
        raise httpx.ConnectError("Remote TTS offline")

    with tempfile.TemporaryDirectory() as tmp:
        app, store = _build_orch(handler_no_fallback, tmp, tts_fallback_enabled=False)
        try:
            with TestClient(app) as client:
                _sign_in(client)
                resp = client.post("/v1/voice/turn", files={"file": ("q.wav", wav_out, "audio/wav")})
                assert resp.status_code == 200
                body = resp.json()
                assert body["status"] == "partial_ok"
                assert body["degraded_mode"] is True
                assert body["llm"]["text"] == "سلام کاربر"
                assert body["tts"]["status"] == "unavailable"
        finally:
            store.close()

    def handler_with_fallback(request: httpx.Request) -> httpx.Response:
        if request.url.host == "tts-remote.lan":
            raise httpx.ConnectError("Remote TTS offline")
        if request.url.host == "tts-local":
            return httpx.Response(200, content=wav_out, headers={"content-type": "audio/wav", "x-audio-duration-ms": "500", "x-processing-time-ms": "40"})
        return handler_no_fallback(request)

    with tempfile.TemporaryDirectory() as tmp:
        app, store = _build_orch(handler_with_fallback, tmp, tts_fallback_enabled=True)
        try:
            with TestClient(app) as client:
                _sign_in(client)
                resp = client.post("/v1/voice/turn", files={"file": ("q.wav", wav_out, "audio/wav")})
                assert resp.status_code == 200
                body = resp.json()
                assert body["status"] == "ok"
                assert body["decision"]["used_fallback"]["tts"] is True
                assert "tts_fallback_used" in body["warnings"]
        finally:
            store.close()
