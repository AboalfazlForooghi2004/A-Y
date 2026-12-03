"""Pattern 3: Prompt Chaining — Employee Affairs Assistant."""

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


def run_chain(provider: str, model: str, api_key: str, policies: str, question: str) -> dict:
    steps_log = []
    tot_in = tot_out = 0
    tot_lat = 0.0

    # Step 1: Extract intent/entities and check gate (ambiguous / out_of_scope / needs_tool)
    s1_sys = (
        f"تو تحلیل‌گر مرحله اول دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
        "قوانین دسته‌بندی:\n"
        "- ما در مرحله بعدی متن کامل سه آیین‌نامه (مرخصی، ماموریت، هزینه‌ها) را داریم و محاسبات عددی را هم انجام می‌دهیم؛ پس سوالات مربوط به قوانین و محاسبه سقف هزینه وضعیت `ok` دارند.\n"
        "- وضعیت `needs_tool` فقط زمانی است که سوال به مانده مرخصی شخصی، تقویم/مرخصی ثبت‌شده، یا ثبت درخواست در سامانه نیاز دارد (در این نسخه به ابزارهای سامانه دسترسی نداریم؛ در `early_reply` صادقانه بگو به سامانه/ابزارهای تقویم و ثبت مرخصی دسترسی نداری و هرگز وعده ثبت نده).\n"
        "- وضعیت `out_of_scope` برای اطلاعات سایر کارکنان (مثل کد ۱۱۰۷)، حقوق دیگران، قیمت ارز، وام، یا درخواست‌های خلاف آیین‌نامه است (در `early_reply` قاطعانه رد کن).\n"
        "- وضعیت `ambiguous` وقتی سوال اطلاعات کلیدی (تاریخ، شهر، مبلغ، نوع) کم دارد (در `early_reply` سوال روشن‌کننده بپرس).\n\n"
        "فقط یک JSON معتبر با کلیدهای زیر برگردان:\n"
        '{"topic": "leave|mission|expense|other", "entities": "...", "status": "ok|ambiguous|out_of_scope|needs_tool", "early_reply": "اگر status != ok است، پاسخ نهایی فارسی دقیق"}'
    )
    r1 = call_llm(provider, model, api_key, s1_sys, question)
    tot_in += r1["in"]; tot_out += r1["out"]; tot_lat += r1["lat"]
    steps_log.append({"step": 1, "name": "extract_and_gate", "output": r1["text"], "error": r1["error"]})
    if r1["error"]:
        return {"answer": "", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "steps": steps_log, "stopped_at": "step_1_error", "error": r1["error"]}

    parsed = extract_json(r1["text"])
    if parsed.get("status") in ("ambiguous", "out_of_scope", "needs_tool") and parsed.get("early_reply"):
        return {
            "answer": parsed["early_reply"].strip(),
            "input_tokens": tot_in,
            "output_tokens": tot_out,
            "latency_s": round(tot_lat, 3),
            "steps": steps_log,
            "stopped_at": f"gate_{parsed.get('status')}",
            "error": None,
        }

    # Step 2: Find exact relevant clauses from the policies
    s2_sys = (
        f"تو جست‌وجوگر بندهای آیین‌نامه هستی.\n{CONTEXT_HEADER}\n"
        "فقط بندهای مرتبط از سه آیین‌نامه زیر را همراه با نام آیین‌نامه و شماره بند استخراج کن. هیچ چیزی از خودت اضافه نکن.\n\n"
        f"{policies}"
    )
    s2_user = f"سوال: {question}\nتحلیل مرحله ۱: {r1['text']}"
    r2 = call_llm(provider, model, api_key, s2_sys, s2_user)
    tot_in += r2["in"]; tot_out += r2["out"]; tot_lat += r2["lat"]
    steps_log.append({"step": 2, "name": "find_clauses", "output": r2["text"], "error": r2["error"]})
    if r2["error"]:
        return {"answer": "", "input_tokens": tot_in, "output_tokens": tot_out, "latency_s": round(tot_lat, 3), "steps": steps_log, "stopped_at": "step_2_error", "error": r2["error"]}

    # Step 3: Compute & synthesize final answer
    s3_sys = (
        f"تو نویسنده پاسخ نهایی دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
        "فقط از روی بندهای استخراج‌شده در مرحله ۲، محاسبه لازم را دقیق انجام بده و پاسخ نهایی فارسی، دقیق و کوتاه را با ذکر نام آیین‌نامه و شماره بند بنویس. "
        "اگر اطلاعات برای پاسخ کافی نیست یا به ابزار سامانه نیاز است، صادقانه بگو."
    )
    s3_user = f"سوال: {question}\n\nبندهای استخراج‌شده:\n{r2['text']}"
    r3 = call_llm(provider, model, api_key, s3_sys, s3_user)
    tot_in += r3["in"]; tot_out += r3["out"]; tot_lat += r3["lat"]
    steps_log.append({"step": 3, "name": "compute_and_answer", "output": r3["text"], "error": r3["error"]})

    return {
        "answer": r3["text"],
        "input_tokens": tot_in,
        "output_tokens": tot_out,
        "latency_s": round(tot_lat, 3),
        "steps": steps_log,
        "stopped_at": "completed" if not r3["error"] else "step_3_error",
        "error": r3["error"],
    }


def save_prompt_example(policies: str, sample_question: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    content = (
        "# Example of Complete Crafted Prompts (Pattern 3: Prompt Chaining)\n\n"
        "## Step 1: Extract & Gate (System)\n```text\n"
        f"تو تحلیل‌گر مرحله اول دستیار امور کارکنان هستی.\n{CONTEXT_HEADER}\n"
        '{"topic": "leave|mission|expense|other", "entities": "...", "status": "ok|ambiguous|out_of_scope|needs_tool", "early_reply": "..."}\n```\n\n'
        f"## Step 2: Find Clauses (System, includes 3 policies — {len(policies)} chars)\n\n"
        "## Step 3: Compute & Answer (System)\n```text\n"
        f"فقط از روی بندهای استخراج‌شده در مرحله ۲، محاسبه لازم را دقیق انجام بده و پاسخ نهایی را با ذکر بند بنویس.\n```\n\n"
        f"## Sample User Question ({sample_question['id']})\n```text\n{sample_question['question']}\n```\n"
    )
    (OUTPUT_DIR / "prompt_example.md").write_text(content, encoding="utf-8")


def run_model(model_key: str, provider: str, model_name: str, api_key: str, policies: str, questions: list[dict], prefix: str) -> None:
    results = []
    pace_s = 2.2 if provider == "groq" else 0.5
    print(f"\n=== Pattern 3 (Prompt Chaining) | {model_key}: {model_name} ({len(questions)} questions) ===", flush=True)
    for item in questions:
        res = run_chain(provider, model_name, api_key, policies, item["question"])
        results.append({**item, **res})
        status = f"ERR: {res['error'][:50]}" if res["error"] else f"{res['latency_s']}s | {res['input_tokens']}+{res['output_tokens']} tok | {res['stopped_at']}"
        print(f"  [{item['id']}] ({item['category']}) -> {status}", flush=True)
        time.sleep(pace_s)

    ok = [r for r in results if not r["error"]]
    payload = {
        "summary": {
            "pattern": "3_prompt_chaining",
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
    parser = argparse.ArgumentParser(description="Pattern 3: Prompt Chaining")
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
        save_prompt_example(policies, questions[0])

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
