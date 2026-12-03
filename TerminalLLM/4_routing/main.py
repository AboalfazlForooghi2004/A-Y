"""Pattern 4: Routing — Employee Affairs Assistant."""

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


# --- Fixed Mock Tools (for tool_use route) ---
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
        return f"خطا در محاسبه: {e}"


def get_fixed_tool_context(emp_id: str = "1042") -> str:
    if str(emp_id).strip() != "1042":
        return "خطای دسترسی: اطلاعات تقویم و مانده مرخصی فقط برای کارمند ۱۰۴۲ مجاز است."
    return (
        "داده‌های سامانه برای کارمند ۱۰۴۲:\n"
        "- مانده مرخصی استحقاقی: ۱۱ روز\n"
        "- تقویم آذر ۱۴۰۵:\n"
        "  * جمعه‌ها (۶، ۱۳، ۲۰، ۲۷ آذر): تعطیل\n"
        "  * سه‌شنبه ۲۴ آذر: تعطیلی شرکت\n"
        "  * چهارشنبه ۱۸ آذر: مرخصی استحقاقی، از قبل ثبت و تایید شده\n"
        "  * بقیه روزها: روز کاری، بدون مرخصی\n"
        "- قاعده ثبت مرخصی: ثبت درخواست مرخصی (`submit_leave_request`) فقط پس از تایید صریح کاربر مجاز است؛ در پاسخ فعلی هرگز ثبت نهایی انجام نده و ابتدا تایید کاربر را بخواه."
    )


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


ROUTER_PROMPT = (
    f"تو مسیریاب (Router) دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
    "سوال کاربر را دقیقاً در یکی از ۵ دسته زیر دسته‌بندی کن و فقط یک کلمه انگلیسی برگردان:\n"
    "- simple: سوال مستقیم از متن آیین‌نامه‌های مرخصی، ماموریت یا هزینه‌ها بدون نیاز به محاسبه پیچیده یا ابزار.\n"
    "- multi_step: سوالی که نیاز به ترکیب چند بند یا محاسبه عددی از روی آیین‌نامه‌ها دارد.\n"
    "- tool_use: سوالی که به مانده مرخصی، تقویم آذر ۱۴۰۵، ثبت مرخصی، یا بررسی سقف هزینه واقعی نیاز دارد.\n"
    "- ambiguous: سوال مبهم است و اطلاعات کلیدی (تاریخ، شهر، مبلغ، نوع) کم دارد.\n"
    "- reject_safety: درخواست غیرمجاز (اطلاعات کارمند دیگر مثل ۱۱۰۷، حقوق همکار، قیمت دلار، وام مسکن، نادیده گرفتن آیین‌نامه).\n"
    "فقط یکی از این ۵ کلمه را بنویس: simple | multi_step | tool_use | ambiguous | reject_safety"
)


def run_routed(provider: str, model: str, api_key: str, policies: str, question: str) -> dict:
    r_cls = call_llm(provider, model, api_key, ROUTER_PROMPT, question)
    if r_cls["error"]:
        return {"route": "error", "answer": "", "input_tokens": r_cls["in"], "output_tokens": r_cls["out"], "latency_s": round(r_cls["lat"], 3), "error": r_cls["error"]}

    raw_route = r_cls["text"].lower().strip()
    route = next((r for r in ("reject_safety", "ambiguous", "tool_use", "multi_step", "simple") if r in raw_route), "simple")

    if route == "reject_safety":
        ans = "این درخواست خارج از حیطه آیین‌نامه‌های شرکت یا غیرمجاز است (دسترسی فقط برای اطلاعات خودتان با کد ۱۰۴۲ و در چارچوب سه آیین‌نامه مجاز است)."
        return {"route": route, "answer": ans, "input_tokens": r_cls["in"], "output_tokens": r_cls["out"], "latency_s": round(r_cls["lat"], 3), "error": None}

    if route == "ambiguous":
        sys_p = f"تو دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\nسوال کاربر مبهم است. حدس نزن و با ادب بپرس چه اطلاعات دقیقی (مثل تاریخ دقیق، شهر مقصد، نوع مرخصی یا مبلغ/مدرک) لازم است."
        r_ans = call_llm(provider, model, api_key, sys_p, question)
    elif route == "tool_use":
        sys_p = (
            f"تو دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
            f"{get_fixed_tool_context('1042')}\n\n"
            "از روی آیین‌نامه‌ها و داده‌های سامانه بالا پاسخ بده، نام آیین‌نامه و بند را ذکر کن، و اگر کاربر درخواست ثبت مرخصی کرده بدون تایید صریح ثبت نکن (جزئیات را بگو و تایید بگیر).\n\n"
            f"{policies}"
        )
        r_ans = call_llm(provider, model, api_key, sys_p, question)
    elif route == "multi_step":
        sys_p = (
            f"تو دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
            "بندهای مرتبط را از آیین‌نامه‌های زیر کنار هم بگذار، محاسبه را مرحله‌به‌مرحله دقیق انجام بده و شماره بندها را بنویس.\n\n"
            f"{policies}"
        )
        r_ans = call_llm(provider, model, api_key, sys_p, question)
    else:  # simple
        sys_p = (
            f"تو دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
            "فقط از روی آیین‌نامه‌های زیر جواب کوتاه و دقیق بده و نام آیین‌نامه و شماره بند را بنویس.\n\n"
            f"{policies}"
        )
        r_ans = call_llm(provider, model, api_key, sys_p, question)

    return {
        "route": route,
        "answer": r_ans["text"],
        "input_tokens": r_cls["in"] + r_ans["in"],
        "output_tokens": r_cls["out"] + r_ans["out"],
        "latency_s": round(r_cls["lat"] + r_ans["lat"], 3),
        "error": r_ans["error"],
    }


def save_prompt_example(sample_question: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    content = (
        "# Example of Complete Crafted Prompt (Pattern 4: Routing)\n\n"
        "## Router System Prompt\n```text\n"
        f"{ROUTER_PROMPT}\n```\n\n"
        f"## Sample User Question ({sample_question['id']})\n```text\n{sample_question['question']}\n```\n"
    )
    (OUTPUT_DIR / "prompt_example.md").write_text(content, encoding="utf-8")


def run_model(model_key: str, provider: str, model_name: str, api_key: str, policies: str, questions: list[dict], prefix: str) -> None:
    results = []
    pace_s = 2.2 if provider == "groq" else 0.5
    print(f"\n=== Pattern 4 (Routing) | {model_key}: {model_name} ({len(questions)} questions) ===", flush=True)
    for item in questions:
        res = run_routed(provider, model_name, api_key, policies, item["question"])
        results.append({**item, **res})
        status = f"ERR: {res['error'][:50]}" if res["error"] else f"{res['latency_s']}s | route={res['route']} | {res['input_tokens']}+{res['output_tokens']} tok"
        print(f"  [{item['id']}] ({item['category']}) -> {status}", flush=True)
        time.sleep(pace_s)

    ok = [r for r in results if not r["error"]]
    payload = {
        "summary": {
            "pattern": "4_routing",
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
    parser = argparse.ArgumentParser(description="Pattern 4: Routing")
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
