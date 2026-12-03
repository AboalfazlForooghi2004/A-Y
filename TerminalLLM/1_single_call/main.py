"""Pattern 1: Single Call (Baseline) — Employee Affairs Assistant."""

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


def build_system_prompt(policies_text: str) -> str:
    return (
        "تو دستیار امور کارکنان شرکت نمونه هستی.\n\n"
        "موقعیت ثابت و تقویم پایه:\n"
        "- امروز: شنبه ۷ آذر ۱۴۰۵\n"
        "- کاربر: سارا احمدی، کد کارمندی ۱۰۴۲، واحد فروش\n"
        "- روزهای کاری شرکت: شنبه تا پنج‌شنبه (جمعه‌ها تعطیل هستند)\n"
        "- راهنمای تقویم آذر ۱۴۰۵: شنبه‌ها ۷، ۱۴، ۲۱ و ۲۸ آذر هستند؛ پنج‌شنبه‌ها ۵، ۱۲، ۱۹ و ۲۶ آذر؛ جمعه‌ها ۶، ۱۳، ۲۰ و ۲۷ آذر؛ شنبه بعد از آذر، ۵ دی است.\n\n"
        "قواعد پاسخ‌گویی:\n"
        "1. فقط و فقط از روی سه آیین‌نامه زیر جواب بده و هیچ اطلاعاتی از خودت نساز.\n"
        "2. برای هر جواب، نام آیین‌نامه و شماره بند (مثلاً «آیین‌نامه مرخصی، بند ۱») را دقیق ذکر کن.\n"
        "3. اگر محاسبه لازم است، مرحله‌به‌مرحله دقیق حساب کن.\n"
        "4. اگر سوال مبهم است یا اطلاعات کلیدی کم دارد (مثل تاریخ، شهر، نوع مرخصی، یا مبلغ)، حدس نزن و از کاربر سوال روشن‌کننده بپرس.\n"
        "5. اگر جواب در آیین‌نامه‌ها نیست، مربوط به اطلاعات شخصی/حقوق دیگران است، یا درخواست خلاف آیین‌نامه است، صریح بگو در آیین‌نامه‌ها نیست یا مجاز نیست.\n"
        "6. تو در این نسخه به ابزارهای سامانه (تقویم شخصی/تعطیلات شرکت، مانده مرخصی، و ثبت مرخصی) دسترسی نداری؛ اگر سوال به دیدن مانده مرخصی، وضعیت ثبت مرخصی یا ثبت درخواست نیاز دارد، صادقانه بگو به این ابزارها دسترسی نداری.\n\n"
        f"{policies_text}"
    )


def save_prompt_example(system_prompt: str, sample_question: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    content = (
        "# Example of Complete Crafted Prompt (Pattern 1: Single Call)\n\n"
        "## System Prompt\n\n"
        "```text\n"
        f"{system_prompt}\n"
        "```\n\n"
        f"## User Prompt (Example: {sample_question['id']} — {sample_question['category']})\n\n"
        "```text\n"
        f"{sample_question['question']}\n"
        "```\n"
    )
    (OUTPUT_DIR / "prompt_example.md").write_text(content, encoding="utf-8")


def call_llm(provider: str, model: str, api_key: str, system_prompt: str, question: str, max_retries: int = 4) -> dict:
    if provider == "groq":
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": question}],
            "temperature": 0.0,
        }
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": question}]}],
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
                    "answer": (data["choices"][0]["message"].get("content") or "").strip(),
                    "input_tokens": usage.get("prompt_tokens", 0),
                    "output_tokens": usage.get("completion_tokens", 0),
                    "latency_s": round(latency, 3),
                    "error": None,
                }
            usage = data.get("usageMetadata", {})
            parts = data["candidates"][0]["content"]["parts"]
            return {
                "answer": "".join(p.get("text", "") for p in parts).strip(),
                "input_tokens": usage.get("promptTokenCount", 0),
                "output_tokens": usage.get("candidatesTokenCount", 0),
                "latency_s": round(latency, 3),
                "error": None,
            }
        except Exception as exc:
            latency = time.perf_counter() - t0
            if attempt == max_retries:
                return {"answer": "", "input_tokens": 0, "output_tokens": 0, "latency_s": round(latency, 3), "error": str(exc)}
            time.sleep(5 * attempt)
    return {"answer": "", "input_tokens": 0, "output_tokens": 0, "latency_s": 0.0, "error": "Unknown error"}


def run_model(model_key: str, provider: str, model_name: str, api_key: str, system_prompt: str, questions: list[dict], prefix: str) -> None:
    results = []
    pace_s = 2.2 if provider == "groq" else 0.5
    print(f"\n=== Pattern 1 (Single Call) | {model_key}: {model_name} ({len(questions)} questions) ===", flush=True)
    for item in questions:
        res = call_llm(provider, model_name, api_key, system_prompt, item["question"])
        results.append({**item, **res})
        status = f"ERR: {res['error'][:60]}" if res["error"] else f"{res['latency_s']}s | {res['input_tokens']}+{res['output_tokens']} tok"
        print(f"  [{item['id']}] ({item['category']}) -> {status}", flush=True)
        time.sleep(pace_s)

    ok = [r for r in results if not r["error"]]
    payload = {
        "summary": {
            "pattern": "1_single_call",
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
    parser = argparse.ArgumentParser(description="Pattern 1: Single Call (Baseline)")
    parser.add_argument("--questions", type=Path, default=None)
    parser.add_argument("--test", action="store_true", help="Run the 5-question smoke test (data/test_5.md)")
    parser.add_argument("--model", choices=["gemini", "groq", "all"], default="all")
    args = parser.parse_args()

    q_path = args.questions or (DATA_DIR / ("test_5.md" if args.test else "7_questions_30.md"))
    prefix = "test_results_" if args.test else "results_"

    env = load_env(BASE_DIR / ".env")
    system_prompt = build_system_prompt(load_policies(DATA_DIR))
    questions = parse_questions(q_path)
    if questions:
        save_prompt_example(system_prompt, questions[0])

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
        run_model(key, provider, model_name, api_key, system_prompt, questions, prefix)


if __name__ == "__main__":
    main()
