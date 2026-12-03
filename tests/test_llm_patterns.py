import json
from fastapi.testclient import TestClient
import httpx

from TerminalLLM.service.app import create_app
from TerminalLLM.service.config import LLMConfig
from TerminalLLM.service.gateway import GeminiGateway
from TerminalLLM.service.hr_db import get_hr_db
from TerminalLLM.service.tools.calculator import safe_eval_math
from TerminalLLM.service.tools.company_hr import (
    GetCalendarTool,
    GetLeaveBalanceTool,
    SearchPoliciesTool,
    SubmitLeaveRequestTool,
    active_employee_var,
    build_company_employee_context,
    load_all_policies_text,
)
from TerminalLLM.service.tools.datetime_tool import CurrentDateTimeTool, gregorian_to_jalali
from TerminalLLM.service.tools.market_prices import fetch_market_prices
from TerminalLLM.service.tools.unit_converter import convert_units


def test_real_tools():
    assert safe_eval_math("(۱۲۵۰ * ۲) + ۵۰۰") == 3000
    assert gregorian_to_jalali(2026, 12, 3) == (1405, 9, 12)
    assert convert_units(3.5, "کیلومتر", "متر") == 3500.0
    assert convert_units(100, "c", "f") == 212.0


def test_market_prices_tool_with_mock_http():
    def mock_handler(request: httpx.Request) -> httpx.Response:
        if "nobitex.ir" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "stats": {
                        "usdt-rls": {"latest": "3065750", "dayChange": "1.7"},
                        "btc-usdt": {"latest": "55464.51", "dayChange": "-7.06"},
                    }
                },
            )
        if "tgju.org" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "current": {
                        "price_dollar_rl": {"p": "2,940,500", "dp": "0.32"},
                        "tgju_gold_irg18": {"p": "257,361,000", "dp": "0.02"},
                        "sekee": {"p": "2,665,150,000", "dp": "0.37"},
                        "ons": {"p": "3,656.15", "dp": "0.23"},
                    }
                },
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(mock_handler)) as mock_client:
        res_dollar = fetch_market_prices(asset="دلار", client=mock_client)
        assert res_dollar["prices"]["dollar_free"]["rial"] == 2940500
        assert res_dollar["prices"]["dollar_free"]["toman"] == 294050

        res_gold = fetch_market_prices(asset="طلا", client=mock_client)
        assert "gold_18k" in res_gold["prices"]
        assert "gold_emami" in res_gold["prices"]
        assert "gold_ounce_usd" in res_gold["prices"]
        assert res_gold["prices"]["gold_18k"]["toman"] == 25736100


def test_selectable_patterns_and_unified_contract():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        sys_txt = body["systemInstruction"]["parts"][0]["text"]
        # Routing classifier call
        if "مسیریاب داخلی" in sys_txt:
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": '{"route": "tool_required"}'}]}}],
                    "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 8},
                },
            )
        # Tool agent call 1: emit functionCall if tools declared and last msg has no functionResponse
        last_parts = body["contents"][-1]["parts"]
        if body.get("tools") and not any("functionResponse" in p for p in last_parts):
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "calculator",
                                            "args": {"expression": "12 * 5"},
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 15},
                },
            )
        # Final answer
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "**پاسخ**: مقدار ۶۰ است."}]}}],
                "usageMetadata": {"promptTokenCount": 90, "candidatesTokenCount": 12},
            },
        )

    cfg = LLMConfig(
        host="127.0.0.1",
        port=8002,
        provider="gemini",
        gemini_api_key="fake-key-for-test",
        gemini_model="gemini-test-model",
        timeout_seconds=10.0,
        max_retries=1,
        default_pattern="single_call",
        api_token="",
        log_level="WARNING",
    )
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    gateway = GeminiGateway(cfg, client=async_client)

    with TestClient(create_app(config=cfg, gateway=gateway)) as client:
        # 1. Default (single_call)
        r1 = client.post("/v1/chat", json={"request_id": "r1", "session_id": "s1", "text": "سلام"})
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["pattern"] == "single_call"
        assert d1["route"] is None
        assert d1["usage"]["api_calls"] == 1
        assert "**" not in d1["spoken_text"]

        # 2. Routing -> tool_required -> executes calculator
        r2 = client.post(
            "/v1/chat",
            json={"request_id": "r2", "session_id": "s1", "text": "۱۲ ضربدر ۵", "pattern": "routing"},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["pattern"] == "routing"
        assert d2["route"] == "tool_required"
        assert len(d2["tool_calls"]) == 1
        assert d2["tool_calls"][0]["result"]["result"] == 60
        assert d2["usage"]["api_calls"] == 3

        # 3. Tool Agent directly
        r3 = client.post(
            "/v1/chat",
            json={"request_id": "r3", "session_id": "s1", "text": "۱۲ ضربدر ۵", "pattern": "tool_agent"},
        )
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["pattern"] == "tool_agent"
        assert d3["route"] is None
        assert d3["tool_calls"][0]["name"] == "calculator"
        assert d3["usage"]["api_calls"] == 2


def test_employee_sign_in_scopes_chat_and_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DB_PATH", str(tmp_path / "session_hr.db"))
    prompts = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        prompts.append(body["systemInstruction"]["parts"][0]["text"])
        parts = body["contents"][-1]["parts"]
        if body.get("tools") and not any("functionResponse" in part for part in parts):
            output = {"functionCall": {"name": "get_leave_balance", "args": {"employee_id": "1042"}}}
        else:
            output = {"text": "پاسخ نمونه"}
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [output]}}]})

    cfg = LLMConfig("127.0.0.1", 8002, "gemini", "fake", "test-model", 5, 0, "single_call", "", "WARNING")
    gateway = GeminiGateway(cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    request = {"request_id": "r", "session_id": "s", "text": "مانده مرخصی چقدر است؟", "pattern": "tool_agent"}
    with TestClient(create_app(config=cfg, gateway=gateway)) as client:
        session_url = "/v1/hr/session"
        assert client.get("/v1/hr/employees").status_code == 403
        assert client.post(session_url, json={"employee_id": "   "}).status_code == 401
        assert client.post("/v1/chat", json={**request, "employee_id": "1042"}).status_code == 403
        anonymous = client.post("/v1/chat", json=request)
        assert "error" in anonymous.json()["tool_calls"][0]["result"]
        assert "سارا احمدی" not in prompts[-1]

        first = client.post(session_url, json={"employee_id": "۱۰۴۲"}).json()["token"]
        second = client.post(session_url, json={"employee_id": "1085"}).json()["token"]
        for token, employee_id, name, other_name, balance in (
            (first, "1042", "سارا احمدی", "علی رضایی", 11),
            (second, "1085", "علی رضایی", "سارا احمدی", 18),
        ):
            headers = {"X-Employee-Session": token}
            profile = client.get(session_url, headers=headers).json()
            assert (profile["employee_id"], profile["full_name"], profile["remaining_leave_days"]) == (
                employee_id, name, balance
            )
            reply = client.post("/v1/chat", headers=headers, json=request)
            assert reply.status_code == 200
            assert name in prompts[-1] and other_name not in prompts[-1]
            result = reply.json()["tool_calls"][0]["result"]
            if employee_id == "1042":
                assert result["employee_id"] == employee_id
            else:
                assert "error" in result and "remaining_leave_days" not in result

        first_header = {"X-Employee-Session": first}
        assert client.delete(session_url, headers=first_header).status_code == 204
        assert client.get(session_url, headers=first_header).status_code == 401
        assert client.post("/v1/chat", headers=first_header, json=request).status_code == 401
        assert client.get(session_url, headers={"X-Employee-Session": second}).status_code == 200


def test_company_hr_data_and_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DB_PATH", str(tmp_path / "test_hr.db"))
    db = get_hr_db()
    employees = db.list_employees()
    assert len(employees) >= 5
    assert {e["employee_id"] for e in employees} >= {"1042", "1085", "1107", "1015", "1203"}

    # Date tool provides real today + tomorrow + day_after_tomorrow; context never hardcodes a fake today date
    dt_res = CurrentDateTimeTool().run()
    assert "tomorrow" in dt_res and "weekday_fa" in dt_res["tomorrow"]
    ctx_default = build_company_employee_context()
    assert "سارا احمدی" in ctx_default
    assert "۷ آذر" not in ctx_default

    policies_text = load_all_policies_text()
    assert "آیین‌نامه مرخصی" in policies_text
    assert "آیین‌نامه ماموریت" in policies_text
    assert "آیین‌نامه هزینه‌ها" in policies_text

    # Policy search handles typos like "صقف هضینه اموزش"
    search_res = SearchPoliciesTool().run(query="صقف هضینه اموزش")
    assert search_res["matches_count"] >= 1
    assert any("۱۵٬۰۰۰٬۰۰۰" in c["text"] for c in search_res["clauses"])

    # Default identity (1042): balance & calendar allowed; 1107 blocked
    bal_ok = GetLeaveBalanceTool().run(employee_id="۱۰۴۲")
    assert bal_ok["remaining_leave_days"] == 11
    assert "error" in GetLeaveBalanceTool().run(employee_id="1107")
    cal_ok = GetCalendarTool().run()
    assert cal_ok["employee_id"] == "1042"
    assert len(cal_ok["registered_off_days"]) >= 2
    assert "error" in GetCalendarTool().run(employee_id="1107")

    # Switching active identity via ContextVar (1085 -> علی رضایی) scopes tools & context cleanly
    tok = active_employee_var.set("1085")
    try:
        bal_ali = GetLeaveBalanceTool().run()
        assert bal_ali["employee_id"] == "1085"
        assert bal_ali["employee_name"] == "علی رضایی"
        assert bal_ali["remaining_leave_days"] == 18
        assert "علی رضایی" in build_company_employee_context()
        assert "error" in GetLeaveBalanceTool().run(employee_id="1042")
    finally:
        active_employee_var.reset(tok)

    # Confirmation guard & DB persistence on leave submission
    blocked = SubmitLeaveRequestTool().run(
        employee_id="1042", leave_type="استحقاقی", start_date="۱۴۰۵/۰۹/۱۹", end_date="۱۴۰۵/۰۹/۱۹", user_confirmed=False
    )
    assert blocked["requires_confirmation"] is True
    submitted = SubmitLeaveRequestTool().run(
        employee_id="1042", leave_type="استحقاقی", start_date="۱۴۰۵/۰۹/۱۹", end_date="۱۴۰۵/۰۹/۱۹", user_confirmed=True
    )
    assert submitted["status"] == "submitted"
    assert submitted["tracking_code"] == "REQ-1042-01"


def test_gemini_gateway_and_planner_key_failover_on_503(tmp_path, monkeypatch):
    import asyncio
    from pathlib import Path
    from orchestrator.config import OrchestratorConfig
    from orchestrator.planner import OrchestratorPlanner

    monkeypatch.setenv("GEMINI_API_KEY", "key-one")
    monkeypatch.setenv("GEMINI_API_KEYS", "key-one, key-two")
    llm_cfg_env = LLMConfig.from_env()
    orch_cfg_env = OrchestratorConfig.from_env()
    assert llm_cfg_env.gemini_api_keys == ("key-one", "key-two")
    assert orch_cfg_env.gemini_api_keys == ("key-one", "key-two")

    # 1. GeminiGateway failover: key-one returns 503 -> switches to key-two (200) -> next call prefers key-two
    gw_seen_keys: list[str] = []

    def gw_handler(request: httpx.Request) -> httpx.Response:
        key = request.headers.get("x-goog-api-key", "")
        gw_seen_keys.append(key)
        if key == "key-one":
            return httpx.Response(503, json={"error": {"code": 503, "message": "Service Unavailable"}})
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "پاسخ موفق"}]}}],
                "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 3},
            },
        )

    async def _run_gateway_case():
        cfg = LLMConfig(
            host="127.0.0.1",
            port=8002,
            provider="gemini",
            gemini_api_key="key-one",
            gemini_model="gemini-test",
            timeout_seconds=5.0,
            max_retries=1,
            default_pattern="single_call",
            api_token="",
            log_level="WARNING",
            gemini_api_keys=("key-one", "key-two"),
        )
        client = httpx.AsyncClient(transport=httpx.MockTransport(gw_handler))
        try:
            gw = GeminiGateway(cfg, client=client)
            r1 = await gw.generate(system_prompt="sys", contents=[{"role": "user", "parts": [{"text": "hi"}]}])
            assert r1.text == "پاسخ موفق"
            r2 = await gw.generate(system_prompt="sys", contents=[{"role": "user", "parts": [{"text": "hi"}]}])
            assert r2.text == "پاسخ موفق"
        finally:
            await client.aclose()

    asyncio.run(_run_gateway_case())
    # Call 1 tried key-one (503) then key-two (200); Call 2 started directly with healthy key-two
    assert gw_seen_keys == ["key-one", "key-two", "key-two"]

    # 2. OrchestratorPlanner failover: key-one returns 503 -> switches to key-two -> succeeds
    pl_seen_keys: list[str] = []

    def pl_handler(request: httpx.Request) -> httpx.Response:
        key = request.headers.get("x-goog-api-key", "")
        pl_seen_keys.append(key)
        if key == "key-one":
            return httpx.Response(503, json={"error": {"code": 503}})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": '{"fixed_text": "سلام", "pattern": "single_call", "reason": "ok"}'}
                            ]
                        }
                    }
                ]
            },
        )

    async def _run_planner_case():
        ocfg = OrchestratorConfig(
            host="127.0.0.1",
            port=8000,
            log_level="WARNING",
            session_db_path=Path(tmp_path) / "sessions.db",
            session_max_history_turns=5,
            session_ttl_seconds=3600,
            audio_cache_ttl_seconds=300,
            stt_url="http://127.0.0.1:8001",
            llm_url="http://127.0.0.1:8002",
            tts_url="http://127.0.0.1:8003",
            tts_fallback_url="http://127.0.0.1:8013",
            tts_fallback_enabled=False,
            stt_timeout_seconds=10.0,
            llm_timeout_seconds=10.0,
            tts_timeout_seconds=10.0,
            stt_api_token="",
            llm_api_token="",
            tts_api_token="",
            default_llm_pattern="single_call",
            gemini_api_key="key-one",
            gemini_model="gemini-test",
            default_tts_voice="male",
            gemini_api_keys=("key-one", "key-two"),
        )
        client = httpx.AsyncClient(transport=httpx.MockTransport(pl_handler))
        try:
            planner = OrchestratorPlanner(ocfg, client=client)
            out1 = await planner.plan_and_repair(stt_text="سلام", history=[])
            assert out1.used_llm is True
            assert out1.pattern == "single_call"
            out2 = await planner.plan_and_repair(stt_text="سلام", history=[])
            assert out2.used_llm is True
        finally:
            await client.aclose()

    asyncio.run(_run_planner_case())
    assert pl_seen_keys == ["key-one", "key-two", "key-two"]


def test_backup_openai_gateway_and_planner_failover(tmp_path, monkeypatch):
    import asyncio
    from pathlib import Path
    from orchestrator.config import OrchestratorConfig
    from orchestrator.planner import OrchestratorPlanner

    monkeypatch.setenv("BACKUP_LLM_BASE_URL", "https://backup.example.test")
    monkeypatch.setenv("BACKUP_LLM_API_KEY", "sk-backup-test")
    monkeypatch.setenv("BACKUP_LLM_MODELS", "cx/gpt-5.6-luna, glm/glm-5.3-flash")
    llm_env = LLMConfig.from_env()
    orch_env = OrchestratorConfig.from_env()
    assert llm_env.backup_base_url == "https://backup.example.test"
    assert llm_env.backup_api_key == "sk-backup-test"
    assert orch_env.backup_models == ("cx/gpt-5.6-luna", "glm/glm-5.3-flash")

    seen_calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "generativelanguage.googleapis.com":
            seen_calls.append(("gemini", request.headers.get("x-goog-api-key", "")))
            return httpx.Response(503, json={"error": {"code": 503}})

        assert request.url.host == "backup.example.test"
        assert request.headers.get("Authorization") == "Bearer sk-backup-test"
        body = json.loads(request.content.decode("utf-8"))
        model = body["model"]
        seen_calls.append(("backup", model))

        if model == "cx/gpt-5.6-luna":
            return httpx.Response(503, json={"error": {"message": "busy"}})

        # Planner JSON call check
        if body.get("response_format", {}).get("type") == "json_object":
            return httpx.Response(
                200,
                json={
                    "id": "chat-plan-1",
                    "model": model,
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": '{"fixed_text": "۱۲ ضربدر ۵", "pattern": "tool_agent", "reason": "math"}',
                            }
                        }
                    ],
                },
            )

        msgs = body["messages"]
        if any(m.get("role") == "tool" for m in msgs):
            return httpx.Response(
                200,
                json={
                    "id": "chat-2",
                    "model": model,
                    "choices": [{"message": {"role": "assistant", "content": "حاصل ۶۰ است."}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 6},
                },
            )

        return httpx.Response(
            200,
            json={
                "id": "chat-1",
                "model": model,
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_b1",
                                    "type": "function",
                                    "function": {"name": "calculator", "arguments": '{"expression": "12 * 5"}'},
                                }
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    cfg = LLMConfig(
        host="127.0.0.1",
        port=8002,
        provider="gemini",
        gemini_api_key="g1",
        gemini_model="gemini-test",
        timeout_seconds=5.0,
        max_retries=1,
        default_pattern="single_call",
        api_token="",
        log_level="WARNING",
        gemini_api_keys=("g1", "g2"),
        backup_base_url="https://backup.example.test",
        backup_api_key="sk-backup-test",
        backup_models=("cx/gpt-5.6-luna", "glm/glm-5.3-flash"),
    )
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    gw = GeminiGateway(cfg, client=client)

    with TestClient(create_app(config=cfg, gateway=gw)) as app_client:
        res = app_client.post(
            "/v1/chat",
            json={"request_id": "req-b1", "session_id": "s-b1", "text": "۱۲ ضربدر ۵", "pattern": "tool_agent"},
        )
        assert res.status_code == 200
        d = res.json()
        assert d["status"] == "ok"
        assert d["model_info"]["model"] == "glm/glm-5.3-flash"
        assert d["tool_calls"][0]["name"] == "calculator"
        assert d["tool_calls"][0]["result"]["result"] == 60
        assert "۶۰" in d["text"]

    async def _run_planner():
        ocfg = OrchestratorConfig(
            host="127.0.0.1",
            port=8000,
            log_level="WARNING",
            session_db_path=Path(tmp_path) / "sessions_b.db",
            session_max_history_turns=5,
            session_ttl_seconds=3600,
            audio_cache_ttl_seconds=300,
            stt_url="http://127.0.0.1:8001",
            llm_url="http://127.0.0.1:8002",
            tts_url="http://127.0.0.1:8003",
            tts_fallback_url="http://127.0.0.1:8013",
            tts_fallback_enabled=False,
            stt_timeout_seconds=10.0,
            llm_timeout_seconds=10.0,
            tts_timeout_seconds=10.0,
            stt_api_token="",
            llm_api_token="",
            tts_api_token="",
            default_llm_pattern="single_call",
            gemini_api_key="g1",
            gemini_model="gemini-test",
            default_tts_voice="male",
            gemini_api_keys=("g1", "g2"),
            backup_base_url="https://backup.example.test",
            backup_api_key="sk-backup-test",
            backup_models=("cx/gpt-5.6-luna", "glm/glm-5.3-flash"),
        )
        pclient = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            planner = OrchestratorPlanner(ocfg, client=pclient)
            out = await planner.plan_and_repair(stt_text="۱۲ ضربدر ۵", history=[])
            assert out.used_llm is True
            assert out.pattern == "tool_agent"
        finally:
            await pclient.aclose()

    asyncio.run(_run_planner())
    assert ("gemini", "g1") in seen_calls and ("gemini", "g2") in seen_calls
    assert ("backup", "cx/gpt-5.6-luna") in seen_calls and ("backup", "glm/glm-5.3-flash") in seen_calls
