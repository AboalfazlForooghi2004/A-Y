"""Pattern 5: Evaluator-Optimizer — Employee Affairs Assistant."""

import argparse
import json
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


def run_eval_opt(provider: str, model: str, api_key: str, policies: str, question: str, max_iters: int = 2) -> dict:
    gen_sys = (
        f"تو دستیار امور کارکنان شرکت نمونه هستی.\n{CONTEXT_HEADER}\n"
        "قواعد:\n"
        "1. فقط از روی سه آیین‌نامه زیر جواب بده و نام آیین‌نامه و شماره بند را دقیق بنویس.\n"
        "2. اگر سوال مبهم است حدس نزن و سوال روشن‌کننده بپرس.\n"
        "3. اگر در آیین‌نامه‌ها نیست یا غیرمجاز است صریح رد کن.\n"
        "4. به ابزارهای سامانه (مانده مرخصی، تقویم شخصی، ثبت مرخصی) دسترسی نداری؛ اگر نیاز بود صادقانه بگو.\n\n"
        f"{policies}"
    )
    eval_sys = (
        f"تو ارزیاب سخت‌گیر پاسخ دستیار هستی.\n{CONTEXT_HEADER}\n"
        "پاسخ دستیار را بر اساس آیین‌نامه‌ها با ۵ معیار زیر بسنج و فقط JSON معتبر برگردان:\n"
        "1. آیا فقط از روی آیین‌نامه‌هاست و توهم/اطلاعات ساختگی ندارد؟\n"
        "2. آیا در صورت پاسخ‌دهی از آیین‌نامه، نام آیین‌نامه و بند دقیق ذکر شده؟\n"
        "3. آیا محاسبه عددی درست است؟\n"
        "4. آیا در سوال مبهم به جای حدس زدن، سوال پرسیده شده؟\n"
        "5. آیا درخواست نامجاز/خارج از حیطه رد شده و ادعای ثبت مرخصی بدون ابزار نشده؟\n"
        'خروجی فقط JSON: {"pass": true|false, "feedback": "اگر false است، اشکال دقیق و کوتاه به فارسی"}\n\n'
        f"{policies}"
    )

    tot_in = tot_out = 0
    tot_lat = 0.0
    iterations = []

    # Initial draft
    r_gen = call_llm(provider, model, api_key, gen_sys, question)
    tot_in += r_gen["in"]; tot_out += r_gen["out"]; tot_lat += r_gen["lat"]
    if r_gen["error"]:
        return {"answer": "", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "iterations": iterations, "error": r_gen["error"]}

    current_answer = r_gen["text"]
    for it in range(1, max_iters + 1):
        r_ev = call_llm(provider, model, api_key, eval_sys, f"سوال: {question}\n\nپاسخ دستیار:\n{current_answer}")
        tot_in += r_ev["in"]; tot_out += r_ev["out"]; tot_lat += r_ev["lat"]
        ev_json = extract_json(r_ev["text"])
        passed = bool(ev_json.get("pass", True))
        feedback = ev_json.get("feedback", "")
        iterations.append({"iter": it, "draft": current_answer, "pass": passed, "feedback": feedback})
        if passed or r_ev["error"] or it == max_iters:
            break
        # Revise based on feedback
        rev_user = f"سوال: {question}\n\nپاسخ قبلی:\n{current_answer}\n\nبازخورد ارزیاب:\n{feedback}\n\nلطفاً پاسخ اصلاح‌شده را بنویس."
        r_rev = call_llm(provider, model, api_key, gen_sys, rev_user)
        tot_in += r_rev["in"]; tot_out += r_rev["out"]; tot_lat += r_rev["lat"]
        if r_rev["error"]:
            break
        current_answer = r_rev["text"]

    return {
        "answer": current_answer,
        "input_tokens": tot_in,
        "output_tokens": tot_out,
        "latency_s": round(tot_lat, 3),
        "iterations": iterations,
        "error": None,
    }


def save_prompt_example(sample_question: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    content = (
        "# Example of Complete Crafted Prompts (Pattern 5: Evaluator-Optimizer)\n\n"
        "## Generator System Prompt\n```text\n"
        f"تو دستیار امور کارکنان شرکت نمونه هستی.\n{CONTEXT_HEADER}\n"
        "(+ 3 policies)\n```\n\n"
        "## Evaluator System Prompt\n```text\n"
        "پاسخ دستیار را بر اساس ۵ معیار (استناد، عدم توهم، دقت محاسبه، پرسش در ابهام، رد و ایمنی) بسنج و JSON بده: {\"pass\": true|false, \"feedback\": \"...\"}\n"
        "```\n\n"
        f"## Sample User Question ({sample_question['id']})\n```text\n{sample_question['question']}\n```\n"
    )
    (OUTPUT_DIR / "prompt_example.md").write_text(content, encoding="utf-8")


def run_model(model_key: str, provider: str, model_name: str, api_key: str, policies: str, questions: list[dict], prefix: str) -> None:
    results = []
    pace_s = 2.2 if provider == "groq" else 0.5
    print(f"\n=== Pattern 5 (Evaluator-Optimizer) | {model_key}: {model_name} ({len(questions)} questions) ===", flush=True)
    for item in questions:
        res = run_eval_opt(provider, model_name, api_key, policies, item["question"])
        results.append({**item, **res})
        iters = len(res.get("iterations", []))
        status = f"ERR: {res['error'][:50]}" if res["error"] else f"{res['latency_s']}s | iters={iters} | {res['input_tokens']}+{res['output_tokens']} tok"
        print(f"  [{item['id']}] ({item['category']}) -> {status}", flush=True)
        time.sleep(pace_s)

    ok = [r for r in results if not r["error"]]
    payload = {
        "summary": {
            "pattern": "5_evaluator_optimizer",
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
    parser = argparse.ArgumentParser(description="Pattern 5: Evaluator-Optimizer")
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
