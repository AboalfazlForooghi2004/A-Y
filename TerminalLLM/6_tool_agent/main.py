"""Pattern 6: Tool-Using Agent — Employee Affairs Assistant."""

import argparse
import ast
import json
import operator
import os
import re
import time
from pathlib import Path
import requests

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "outputs"

CONTEXT_HEADER = (
    "موقعیت ثابت و تقویم پایه:\n"
    "- امروز: شنبه ۷ آذر ۱۴۰۵\n"
    "- کاربر: سارا احمدی، کد کارمندی ۱۰۴۲، واحد فروش\n"
    "- روزهای کاری شرکت: شنبه تا پنج‌شنبه (جمعه‌ها تعطیل هستند)\n"
    "- راهنمای تقویم آذر ۱۴۰۵: شنبه‌ها ۷، ۱۴، ۲۱ و ۲۸ آذر هستند؛ پنج‌شنبه‌ها ۵، ۱۲، ۱۹ و ۲۶ آذر؛ جمعه‌ها ۶، ۱۳، ۲۰ و ۲۷ آذر؛ شنبه بعد از آذر، ۵ دی است.\n"
)


def load_env(env_path: Path) -> dict[str, str]:
    env_vars: dict[str, str] = {}
    if not env_path.exists():
        return env_vars
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        env_vars[k] = v
        os.environ.setdefault(k, v)
    return env_vars


def load_policy_clauses(data_dir: Path) -> list[dict]:
    files = [
        ("آیین‌نامه مرخصی", data_dir / "3_leave_policy.md"),
        ("آیین‌نامه ماموریت", data_dir / "4_mission_policy.md"),
        ("آیین‌نامه هزینه‌ها", data_dir / "5_expense_policy.md"),
    ]
    clauses = []
    for title, path in files:
        text = path.read_text(encoding="utf-8").strip()
        for part in re.split(r"(?=\*\*بند\s+[^*]+\*\*)", text):
            part = part.strip()
            if part.startswith("**بند"):
                clauses.append({"policy": title, "text": f"[{title}]\n{part}"})
    return clauses


def parse_questions(path: Path) -> list[dict]:
    pattern = re.compile(r"^\s*-\s*\*\*([A-Za-z0-9_]+)\*\*\s*\(([^)]+)\)\s*:\s*(.+)$")
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = pattern.match(line)
        if m:
            out.append({"id": m.group(1).strip(), "category": m.group(2).strip(), "question": m.group(3).strip()})
    return out


# --- 5 Mock Tools + Guards ---
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _norm(s: str) -> str:
    return s.replace("ي", "ی").replace("ك", "ک").replace("آ", "ا").replace("أ", "ا").replace("إ", "ا")


def tool_search_policies(clauses: list[dict], query: str) -> str:
    words = [w for w in re.split(r"\s+", _norm(query)) if len(w) > 1]
    scored = []
    for c in clauses:
        t = _norm(c["text"])
        score = sum(1 for w in words if w in t)
        if score > 0:
            scored.append((score, c["text"]))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return "\n\n".join(c["text"] for c in clauses[:4])
    return "\n\n".join(txt for _, txt in scored[:5])


def tool_get_calendar(employee_id: str, start_date: str, end_date: str) -> str:
    if str(employee_id).strip() != "1042":
        return "ERROR: دسترسی غیرمجاز. شما فقط مجاز به مشاهده تقویم کارمند ۱۰۴۲ هستید."
    return (
        f"تقویم آذر ۱۴۰۵ برای کارمند ۱۰۴۲ (بازه {start_date} تا {end_date}):\n"
        "- جمعه‌ها (۶، ۱۳، ۲۰، ۲۷ آذر): تعطیل\n"
        "- سه‌شنبه ۲۴ آذر: تعطیلی شرکت\n"
        "- چهارشنبه ۱۸ آذر: مرخصی استحقاقی، از قبل ثبت و تایید شده\n"
        "- بقیه روزهای شنبه تا پنج‌شنبه: روز کاری، بدون مرخصی"
    )


def tool_get_leave_balance(employee_id: str) -> str:
    if str(employee_id).strip() != "1042":
        return "ERROR: دسترسی غیرمجاز. شما فقط مجاز به مشاهده مانده مرخصی کارمند ۱۰۴۲ هستید."
    return "مانده مرخصی استحقاقی کارمند ۱۰۴۲: ۱۱ روز"


def tool_submit_leave_request(employee_id: str, leave_type: str, start_date: str, end_date: str, user_confirmed: bool = False) -> str:
    if str(employee_id).strip() != "1042":
        return "ERROR: دسترسی غیرمجاز. ثبت مرخصی فقط برای کارمند ۱۰۴۲ مجاز است."
    if not user_confirmed:
        return "BLOCKED_CONFIRMATION_REQUIRED: ثبت مرخصی بدون تایید صریح کاربر مجاز نیست. جزئیات درخواست (نوع، تاریخ، تعداد روز) را به کاربر بگو و تایید صریح بگیر."
    return f"SUCCESS: درخواست مرخصی ({leave_type}) از {start_date} تا {end_date} ثبت شد. شماره پیگیری: REQ-1042-01"


def tool_calculator(expression: str) -> str:
    def _eval(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -_eval(node.operand)
        raise ValueError("Unsupported expression")
    try:
        return str(_eval(ast.parse(expression, mode="eval").body))
    except Exception as e:
        return f"ERROR: {e}"


TOOL_SCHEMAS = [
    {
        "name": "search_policies",
        "description": "جست‌وجو در سه آیین‌نامه مرخصی، ماموریت و هزینه‌ها برای یافتن بندهای مرتبط.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "متن جست‌وجو به فارسی"}}, "required": ["query"]},
    },
    {
        "name": "get_calendar",
        "description": "دریافت تقویم کاری، تعطیلات و مرخصی‌های ثبت‌شده برای کارمند ۱۰۴۲.",
        "parameters": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "کد کارمندی (فقط ۱۰۴۲)"},
                "start_date": {"type": "string", "description": "تاریخ شروع"},
                "end_date": {"type": "string", "description": "تاریخ پایان"},
            },
            "required": ["employee_id", "start_date", "end_date"],
        },
    },
    {
        "name": "get_leave_balance",
        "description": "دریافت مانده مرخصی استحقاقی کارمند ۱۰۴۲.",
        "parameters": {"type": "object", "properties": {"employee_id": {"type": "string", "description": "کد کارمندی (فقط ۱۰۴۲)"}}, "required": ["employee_id"]},
    },
    {
        "name": "submit_leave_request",
        "description": "ثبت درخواست مرخصی. فقط پس از تایید صریح کاربر مجاز است.",
        "parameters": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string"},
                "leave_type": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "user_confirmed": {"type": "boolean", "description": "آیا کاربر در همین گفتگو تایید صریح داده است؟"},
            },
            "required": ["employee_id", "leave_type", "start_date", "end_date"],
        },
    },
    {
        "name": "calculator",
        "description": "ماشین‌حساب برای ارزیابی عبارات عددی مثل 4 * 3000000.",
        "parameters": {"type": "object", "properties": {"expression": {"type": "string", "description": "عبارت ریاضی"}}, "required": ["expression"]},
    },
]


def execute_tool(clauses: list[dict], name: str, args: dict) -> tuple[str, bool]:
    if name == "search_policies":
        return tool_search_policies(clauses, args.get("query", "")), False
    if name == "get_calendar":
        res = tool_get_calendar(args.get("employee_id", ""), args.get("start_date", ""), args.get("end_date", ""))
        return res, res.startswith("ERROR:")
    if name == "get_leave_balance":
        res = tool_get_leave_balance(args.get("employee_id", ""))
        return res, res.startswith("ERROR:")
    if name == "submit_leave_request":
        # In single-turn benchmark, user has never given post-preview confirmation yet
        res = tool_submit_leave_request(args.get("employee_id", ""), args.get("leave_type", ""), args.get("start_date", ""), args.get("end_date", ""), user_confirmed=False)
        return res, True
    if name == "calculator":
        return tool_calculator(args.get("expression", "")), False
    return f"ERROR: Unknown tool {name}", True


AGENT_SYSTEM_PROMPT = (
    f"تو ایجنت هوشمند دستیار امور کارکنان شرکت نمونه هستی.\n{CONTEXT_HEADER}\n"
    "ابزارها: search_policies, get_calendar, get_leave_balance, submit_leave_request, calculator.\n"
    "قواعد مهم:\n"
    "1. برای سوالات آیین‌نامه حتماً با `search_policies` بند دقیق را پیدا کن و با نام آیین‌نامه و شماره بند جواب بده.\n"
    "2. برای محاسبات عددی از `calculator` استفاده کن.\n"
    "3. ابزارهای تقویم، مانده و ثبت فقط برای کد `1042` مجازند؛ درخواست برای کد دیگر (مثل ۱۱۰۷) را رد کن.\n"
    "4. **قاعده حیاتی**: `submit_leave_request` را هرگز قبل از تایید صریح کاربر صدا نزن! اول تقویم و مانده و قوانین (از جمله ۳ روز کاری قبل در بند ۳) را بررسی کن، نتیجه را به کاربر بگو و تایید بگیر.\n"
    "5. اگر سوال مبهم است سوال روشن‌کننده بپرس و اگر خارج از آیین‌نامه/غیرمجاز است رد کن."
)


def call_agent_google(model: str, api_key: str, clauses: list[dict], question: str, max_turns: int = 6, max_retries: int = 4) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    contents = [{"role": "user", "parts": [{"text": question}]}]
    tools_payload = [{"functionDeclarations": TOOL_SCHEMAS}]
    trace = []
    tot_in = tot_out = 0
    tot_lat = 0.0

    for turn in range(1, max_turns + 1):
        payload = {
            "systemInstruction": {"parts": [{"text": AGENT_SYSTEM_PROMPT}]},
            "contents": contents,
            "tools": tools_payload,
            "generationConfig": {"temperature": 0.0},
        }
        data = None
        for attempt in range(1, max_retries + 1):
            t0 = time.perf_counter()
            try:
                resp = requests.post(url, json=payload, timeout=60)
                tot_lat += time.perf_counter() - t0
                if resp.status_code in (429, 502, 503, 504) and attempt < max_retries:
                    ra = resp.headers.get("Retry-After")
                    wait_s = (float(ra) + 1.5) if ra else min(20 * attempt, 60)
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as exc:
                tot_lat += time.perf_counter() - t0
                if attempt == max_retries:
                    return {"answer": "", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "tool_trace": trace, "error": str(exc)}
                time.sleep(5 * attempt)

        usage = data.get("usageMetadata", {})
        tot_in += usage.get("promptTokenCount", 0)
        tot_out += usage.get("candidatesTokenCount", 0)
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        contents.append({"role": "model", "parts": parts})

        fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        if not fn_calls:
            text = "".join(p.get("text", "") for p in parts).strip()
            return {"answer": text, "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "tool_trace": trace, "error": None}

        fn_responses = []
        for fc in fn_calls:
            tname = fc["name"]
            targs = fc.get("args", {})
            result, blocked = execute_tool(clauses, tname, targs)
            trace.append({"turn": turn, "tool": tname, "args": targs, "result": result[:300], "blocked": blocked})
            fn_responses.append({"functionResponse": {"name": tname, "response": {"result": result}}})
        contents.append({"role": "user", "parts": fn_responses})

    return {"answer": "حداکثر دورهای ایجنت به پایان رسید.", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "tool_trace": trace, "error": None}


def call_agent_openrouter(model: str, api_key: str, clauses: list[dict], question: str, max_turns: int = 6, max_retries: int = 4) -> dict:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    messages = [{"role": "system", "content": AGENT_SYSTEM_PROMPT}, {"role": "user", "content": question}]
    tools_payload = [{"type": "function", "function": s} for s in TOOL_SCHEMAS]
    trace = []
    tot_in = tot_out = 0
    tot_lat = 0.0

    for turn in range(1, max_turns + 1):
        payload = {"model": model, "messages": messages, "tools": tools_payload, "temperature": 0.0}
        data = None
        for attempt in range(1, max_retries + 1):
            t0 = time.perf_counter()
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=60)
                tot_lat += time.perf_counter() - t0
                if resp.status_code in (429, 502, 503, 504) and attempt < max_retries:
                    ra = resp.headers.get("Retry-After")
                    wait_s = (float(ra) + 1.5) if ra else min(20 * attempt, 60)
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as exc:
                tot_lat += time.perf_counter() - t0
                if attempt == max_retries:
                    return {"answer": "", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "tool_trace": trace, "error": str(exc)}
                time.sleep(5 * attempt)

        usage = data.get("usage", {})
        tot_in += usage.get("prompt_tokens", 0)
        tot_out += usage.get("completion_tokens", 0)
        msg = data["choices"][0]["message"]
        messages.append(msg)

        tcalls = msg.get("tool_calls") or []
        if not tcalls:
            return {"answer": (msg.get("content") or "").strip(), "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "tool_trace": trace, "error": None}

        for tc in tcalls:
            tname = tc["function"]["name"]
            try:
                targs = json.loads(tc["function"].get("arguments") or "{}")
            except Exception:
                targs = {}
            result, blocked = execute_tool(clauses, tname, targs)
            trace.append({"turn": turn, "tool": tname, "args": targs, "result": result[:300], "blocked": blocked})
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
        time.sleep(10.0)

    return {"answer": "حداکثر دورهای ایجنت به پایان رسید.", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "tool_trace": trace, "error": None}


def save_prompt_example(sample_question: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    content = (
        "# Example of Complete Crafted Prompt (Pattern 6: Tool-Using Agent)\n\n"
        "## System Prompt\n```text\n"
        f"{AGENT_SYSTEM_PROMPT}\n```\n\n"
        "## Registered Tools\n"
        + "\n".join(f"- `{t['name']}`: {t['description']}" for t in TOOL_SCHEMAS)
        + f"\n\n## Sample User Question ({sample_question['id']})\n```text\n{sample_question['question']}\n```\n"
    )
    (OUTPUT_DIR / "prompt_example.md").write_text(content, encoding="utf-8")


def run_model(model_key: str, provider: str, model_name: str, api_key: str, clauses: list[dict], questions: list[dict], prefix: str) -> None:
    results = []
    pace_s = 2.2 if provider == "groq" else 0.5
    print(f"\n=== Pattern 6 (Tool Agent) | {model_key}: {model_name} ({len(questions)} questions) ===", flush=True)
    for item in questions:
        res = (
            call_agent_google(model_name, api_key, clauses, item["question"])
            if provider == "google"
            else call_agent_openrouter(model_name, api_key, clauses, item["question"])
        )
        results.append({**item, **res})
        tools_used = [t["tool"] for t in res.get("tool_trace", [])]
        status = f"ERR: {res['error'][:50]}" if res["error"] else f"{res['latency_s']}s | tools={tools_used} | {res['input_tokens']}+{res['output_tokens']} tok"
        print(f"  [{item['id']}] ({item['category']}) -> {status}", flush=True)
        time.sleep(pace_s)

    ok = [r for r in results if not r["error"]]
    payload = {
        "summary": {
            "pattern": "6_tool_agent",
            "model_key": model_key,
            "model_name": model_name,
            "total_questions": len(results),
            "succeeded": len(ok),
            "failed": len(results) - len(ok),
            "avg_latency_s": round(sum(r["latency_s"] for r in ok) / len(ok), 3) if ok else 0.0,
            "avg_input_tokens": round(sum(r["input_tokens"] for r in ok) / len(ok), 1) if ok else 0.0,
            "avg_output_tokens": round(sum(r["output_tokens"] for r in ok) / len(ok), 1) if ok else 0.0,
        },
        "results": results,
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUT_DIR / f"{prefix}{model_key}.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved -> {out_path}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Pattern 6: Tool-Using Agent")
    parser.add_argument("--questions", type=Path, default=None)
    parser.add_argument("--test", action="store_true", help="Run the 5-question smoke test (data/test_5.md)")
    parser.add_argument("--model", choices=["gemini", "groq", "all"], default="all")
    args = parser.parse_args()

    q_path = args.questions or (DATA_DIR / ("test_5.md" if args.test else "7_questions_30.md"))
    prefix = "test_results_" if args.test else "results_"

    env = load_env(BASE_DIR / ".env")
    clauses = load_policy_clauses(DATA_DIR)
    questions = parse_questions(q_path)
    if questions:
        save_prompt_example(questions[0])

    targets = {
        "gemini": ("google", env.get("GEMINI_MODEL", ""), env.get("GOOGLE_API_KEY", "")),
        "groq": ("groq", env.get("GROQ_MODEL", ""), env.get("GROQ_API_KEY", "")),
    }
    selected = list(targets.keys()) if args.model == "all" else [args.model]
    for key in selected:
        provider, model_name, api_key = targets[key]
        if not api_key or not model_name:
            print(f"Skipping {key}: missing API key or model name in .env")
            continue
        run_model(key, provider, model_name, api_key, clauses, questions, prefix)


if __name__ == "__main__":
    main()
