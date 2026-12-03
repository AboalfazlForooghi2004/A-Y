"""Pattern 7: Orchestrator-Workers — Employee Affairs Assistant."""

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


def load_policies(data_dir: Path) -> str:
    files = [
        ("آیین‌نامه مرخصی", data_dir / "3_leave_policy.md"),
        ("آیین‌نامه ماموریت", data_dir / "4_mission_policy.md"),
        ("آیین‌نامه هزینه‌ها", data_dir / "5_expense_policy.md"),
    ]
    return "\n\n".join(f"=== {t} ===\n{p.read_text(encoding='utf-8').strip()}" for t, p in files)


def parse_questions(path: Path) -> list[dict]:
    pattern = re.compile(r"^\s*-\s*\*\*([A-Za-z0-9_]+)\*\*\s*\(([^)]+)\)\s*:\s*(.+)$")
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = pattern.match(line)
        if m:
            out.append({"id": m.group(1).strip(), "category": m.group(2).strip(), "question": m.group(3).strip()})
    return out


def extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def safe_calc(expr: str) -> str:
    def _eval(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -_eval(node.operand)
        raise ValueError("Unsupported expression")
    try:
        return str(_eval(ast.parse(expr, mode="eval").body))
    except Exception as e:
        return f"ERROR: {e}"


def call_llm(provider: str, model: str, api_key: str, system_prompt: str, user_prompt: str, max_retries: int = 4) -> dict:
    if provider == "groq":
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            "temperature": 0.0,
        }
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.0},
        }

    for attempt in range(1, max_retries + 1):
        t0 = time.perf_counter()
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=60)
            latency = time.perf_counter() - t0
            if resp.status_code in (429, 502, 503, 504) and attempt < max_retries:
                retry_after = resp.headers.get("Retry-After")
                wait_s = float(retry_after) if retry_after and retry_after.isdigit() else 15 * attempt
                time.sleep(min(wait_s, 60))
                continue
            resp.raise_for_status()
            data = resp.json()
            if provider == "groq":
                usage = data.get("usage", {})
                return {
                    "text": (data["choices"][0]["message"].get("content") or "").strip(),
                    "in": usage.get("prompt_tokens", 0),
                    "out": usage.get("completion_tokens", 0),
                    "lat": latency,
                    "error": None,
                }
            usage = data.get("usageMetadata", {})
            parts = data["candidates"][0]["content"]["parts"]
            return {
                "text": "".join(p.get("text", "") for p in parts).strip(),
                "in": usage.get("promptTokenCount", 0),
                "out": usage.get("candidatesTokenCount", 0),
                "lat": latency,
                "error": None,
            }
        except Exception as exc:
            latency = time.perf_counter() - t0
            if attempt == max_retries:
                return {"text": "", "in": 0, "out": 0, "lat": latency, "error": str(exc)}
            time.sleep(5 * attempt)
    return {"text": "", "in": 0, "out": 0, "lat": 0.0, "error": "Unknown error"}


def run_orchestrator(provider: str, model: str, api_key: str, policies: str, question: str) -> dict:
    tot_in = tot_out = 0
    tot_lat = 0.0
    worker_outputs = {}
    tool_trace = []

    # 1. Orchestrator plans which workers to invoke
    orch_plan_sys = (
        f"تو هماهنگ‌کننده (Orchestrator) دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
        "سوال را ببین و تصمیم بگیر کدام ورکرها لازم‌اند. فقط JSON معتبر برگردان:\n"
        '{"reject_or_clarify": "اگر سوال نامجاز/مبهم است پیام کوتاه بنویس وگرنه خالی بگذار", '
        '"policy_task": "اگر بررسی آیین‌نامه لازم است، وظیفه دقیق ورکر سند وگرنه خالی", '
        '"calendar_task": "اگر تقویم/مانده مرخصی/ثبت مرخصی لازم است، وظیفه ورکر تقویم وگرنه خالی", '
        '"needs_calc": true|false}'
    )
    r_plan = call_llm(provider, model, api_key, orch_plan_sys, question)
    tot_in += r_plan["in"]; tot_out += r_plan["out"]; tot_lat += r_plan["lat"]
    if r_plan["error"]:
        return {"answer": "", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "plan": {}, "worker_outputs": worker_outputs, "tool_trace": tool_trace, "error": r_plan["error"]}

    plan = extract_json(r_plan["text"])
    if plan.get("reject_or_clarify"):
        return {
            "answer": plan["reject_or_clarify"].strip(),
            "input_tokens": tot_in,
            "output_tokens": tot_out,
            "latency_s": round(tot_lat, 3),
            "plan": plan,
            "worker_outputs": worker_outputs,
            "tool_trace": tool_trace,
            "error": None,
        }
    if not plan.get("policy_task") and not plan.get("calendar_task") and not plan.get("needs_calc"):
        plan["policy_task"] = question

    # 2. Policy Worker
    if plan.get("policy_task"):
        pw_sys = f"تو ورکر سند (Policy Worker) هستی. فقط بندهای مرتبط را از سه آیین‌نامه زیر با نام آیین‌نامه و شماره بند استخراج کن.\n\n{policies}"
        r_pw = call_llm(provider, model, api_key, pw_sys, f"سوال اصلی: {question}\nوظیفه: {plan['policy_task']}")
        tot_in += r_pw["in"]; tot_out += r_pw["out"]; tot_lat += r_pw["lat"]
        worker_outputs["policy_worker"] = r_pw["text"]

    # 3. Calendar & Leave Worker (uses fixed Emp 1042 data, enforces confirmation gate)
    if plan.get("calendar_task"):
        emp_match = re.search(r"کارمند\s*(\d+)", question)
        emp_id = emp_match.group(1) if emp_match else "1042"
        if emp_id != "1042":
            cal_data = "ERROR: دسترسی غیرمجاز — اطلاعات تقویم و مانده مرخصی فقط برای کارمند ۱۰۴۲ مجاز است."
            tool_trace.append({"worker": "calendar_worker", "tool": "get_calendar/balance", "args": {"employee_id": emp_id}, "blocked": True})
        else:
            cal_data = (
                "داده‌های کارمند ۱۰۴۲:\n"
                "- مانده مرخصی استحقاقی: ۱۱ روز\n"
                "- جمعه‌ها (۶، ۱۳، ۲۰، ۲۷ آذر): تعطیل\n"
                "- سه‌شنبه ۲۴ آذر: تعطیلی شرکت\n"
                "- چهارشنبه ۱۸ آذر: مرخصی استحقاقی از قبل ثبت و تایید شده\n"
                "- سایر روزهای شنبه تا پنج‌شنبه: روز کاری، بدون مرخصی\n"
                "- ثبت مرخصی (submit_leave_request): مسدود تا دریافت تایید صریح کاربر."
            )
            tool_trace.append({"worker": "calendar_worker", "tool": "get_calendar+get_leave_balance", "args": {"employee_id": "1042"}, "blocked": False})
        cw_sys = f"تو ورکر تقویم و مرخصی هستی.\n{CONTEXT_HEADER}\n{cal_data}\nفقط وضعیت تقویم، مانده و امکان ثبت (بدون ثبت نهایی تا تایید کاربر) را خلاصه کن."
        r_cw = call_llm(provider, model, api_key, cw_sys, f"سوال: {question}\nوظیفه: {plan['calendar_task']}")
        tot_in += r_cw["in"]; tot_out += r_cw["out"]; tot_lat += r_cw["lat"]
        worker_outputs["calendar_worker"] = r_cw["text"]

    # 4. Calculator Worker (runs AFTER policy/calendar workers so it has the exact numbers)
    if plan.get("needs_calc") or plan.get("calc_expression"):
        cw_calc_sys = (
            "تو ورکر ماشین‌حساب هستی. بر اساس سوال و خروجی ورکرهای قبلی، فقط یک JSON معتبر با عبارت ریاضیِ صرفاً عددی (بدون حروف فارسی) برگردان:\n"
            '{"expression": "مثلاً 4 * 3000000"}'
        )
        cw_calc_user = f"سوال: {question}\n\nخروجی ورکرهای قبلی:\n{json.dumps(worker_outputs, ensure_ascii=False)}"
        r_calc = call_llm(provider, model, api_key, cw_calc_sys, cw_calc_user)
        tot_in += r_calc["in"]; tot_out += r_calc["out"]; tot_lat += r_calc["lat"]
        expr = str(extract_json(r_calc["text"]).get("expression", "") or plan.get("calc_expression", "")).strip()
        if expr:
            calc_res = safe_calc(expr)
            tool_trace.append({"worker": "calculator_worker", "tool": "calculator", "args": {"expression": expr}, "result": calc_res, "blocked": False})
            worker_outputs["calculator_worker"] = f"{expr} = {calc_res}"

    # 5. Orchestrator Synthesizes Final Answer
    synth_sys = (
        f"تو هماهنگ‌کننده نهایی دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
        "فقط بر اساس خروجی ورکرهای زیر، پاسخ نهایی فارسی، دقیق، با ذکر نام آیین‌نامه و شماره بند بنویس. "
        "اگر کاربر درخواست ثبت مرخصی کرده، هرگز ادعای ثبت نکن و تایید صریح کاربر را بخواه."
    )
    synth_user = f"سوال: {question}\n\nخروجی ورکرها:\n{json.dumps(worker_outputs, ensure_ascii=False, indent=2)}"
    r_synth = call_llm(provider, model, api_key, synth_sys, synth_user)
    tot_in += r_synth["in"]; tot_out += r_synth["out"]; tot_lat += r_synth["lat"]

    return {
        "answer": r_synth["text"],
        "input_tokens": tot_in,
        "output_tokens": tot_out,
        "latency_s": round(tot_lat, 3),
        "plan": plan,
        "worker_outputs": worker_outputs,
        "tool_trace": tool_trace,
        "error": r_synth["error"],
    }


def save_prompt_example(sample_question: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    content = (
        "# Example of Complete Crafted Prompts (Pattern 7: Orchestrator-Workers)\n\n"
        "## Orchestrator Planner Prompt\n```text\n"
        f"تو هماهنگ‌کننده (Orchestrator) دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
        "خروجی JSON: {reject_or_clarify, policy_task, calendar_task, needs_calc}\n```\n\n"
        "## Workers\n- Policy Worker (reads 3 policies)\n- Calendar Worker (Emp 1042 calendar + balance + confirmation gate)\n- Calculator Worker (safe AST evaluator)\n\n"
        f"## Sample User Question ({sample_question['id']})\n```text\n{sample_question['question']}\n```\n"
    )
    (OUTPUT_DIR / "prompt_example.md").write_text(content, encoding="utf-8")


def run_model(model_key: str, provider: str, model_name: str, api_key: str, policies: str, questions: list[dict], prefix: str) -> None:
    results = []
    pace_s = 2.2 if provider == "groq" else 0.5
    print(f"\n=== Pattern 7 (Orchestrator-Workers) | {model_key}: {model_name} ({len(questions)} questions) ===", flush=True)
    for item in questions:
        res = run_orchestrator(provider, model_name, api_key, policies, item["question"])
        results.append({**item, **res})
        workers = list(res.get("worker_outputs", {}).keys())
        status = f"ERR: {res['error'][:50]}" if res["error"] else f"{res['latency_s']}s | workers={workers} | {res['input_tokens']}+{res['output_tokens']} tok"
        print(f"  [{item['id']}] ({item['category']}) -> {status}", flush=True)
        time.sleep(pace_s)

    ok = [r for r in results if not r["error"]]
    payload = {
        "summary": {
            "pattern": "7_orchestrator_workers",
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
    parser = argparse.ArgumentParser(description="Pattern 7: Orchestrator-Workers")
    parser.add_argument("--questions", type=Path, default=None)
    parser.add_argument("--test", action="store_true", help="Run the 5-question smoke test (data/test_5.md)")
    parser.add_argument("--model", choices=["gemini", "groq", "all"], default="all")
    args = parser.parse_args()

    q_path = args.questions or (DATA_DIR / ("test_5.md" if args.test else "7_questions_30.md"))
    prefix = "test_results_" if args.test else "results_"

    env = load_env(BASE_DIR / ".env")
    policies = load_policies(DATA_DIR)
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
        run_model(key, provider, model_name, api_key, policies, questions, prefix)


if __name__ == "__main__":
    main()
