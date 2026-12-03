"""Reproducible CPU benchmark for TerminalTTS (Piper), TerminalSTT (CPU INT8), and TerminalLLM patterns."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from jiwer import cer, wer
import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "TerminalSTT"))

from TerminalLLM.service.config import LLMConfig  # noqa: E402
from TerminalLLM.service.gateway import GeminiGateway  # noqa: E402
from TerminalLLM.service.registry import build_default_pattern_registry  # noqa: E402
from TerminalLLM.service.schemas import LLMChatRequest  # noqa: E402
from TerminalLLM.service.tools.base import build_default_registry  # noqa: E402
import stt_v2  # noqa: E402

BENCH_SENTENCES = [
    ("s1", "سلام وقت بخیر امروز هوا چطور است"),
    ("s2", "پایتخت ایران شهر تهران است"),
    ("s3", "فاصله سه و نیم کیلومتر برابر با سه هزار و پانصد متر است"),
    ("s4", "حاصل ضرب دوازده در پنج برابر با شصت است"),
    ("s5", "امروز دمای هوا بیست و پنج درجه سانتی‌گراد است"),
]

LLM_BENCH_PROMPTS = [
    ("q1_general", "پایتخت کشور ایران کدام شهر است و به اختصار توضیح بده؟"),
    ("q2_reasoning", "اگر قطاری با سرعت 80 کیلومتر بر ساعت حرکت کند و 2.5 ساعت در راه باشد، چه مسافتی را طی می‌کند؟ مرحله‌به‌مرحله توضیح بده."),
    ("q3_calc", "حاصل دقیق عبارت (1450 * 3) + 275 چیست؟"),
    ("q4_datetime", "امروز چندم و چه روزی از هفته است؟"),
    ("q5_unit", "3.5 کیلومتر چند متر و چند سانتی‌متر است؟"),
]


def _rss_mb() -> float:
    return round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 2)


def run_tts_subprocess(out_dir: Path) -> dict:
    tts_py = ROOT / "TerminalTTS" / ".venv" / "Scripts" / "python.exe"
    script = f"""
import json, os, time, psutil
from pathlib import Path
from config import TTSConfig
from engine import PiperTTSEngine
from normalizer import normalize_for_speech

proc = psutil.Process(os.getpid())
rss0 = proc.memory_info().rss / (1024*1024)
t0 = time.perf_counter()
cfg = TTSConfig.from_env()
eng = PiperTTSEngine(cfg.models_dir, cfg.voice, auto_download=False)
load_s = round(time.perf_counter() - t0, 3)
rss1 = proc.memory_info().rss / (1024*1024)
samples = {json.dumps(BENCH_SENTENCES, ensure_ascii=False)}
out_dir = Path(r"{out_dir}")
out_dir.mkdir(parents=True, exist_ok=True)
tot_synth = 0.0
tot_dur = 0.0
for sid, txt in samples:
    norm = normalize_for_speech(txt)
    ts0 = time.perf_counter()
    wav, dur = eng.synthesize_wav(norm)
    tot_synth += time.perf_counter() - ts0
    tot_dur += dur
    (out_dir / f"{{sid}}.wav").write_bytes(wav)
print(json.dumps({{
    "voice": cfg.voice,
    "load_seconds": load_s,
    "samples": len(samples),
    "total_audio_seconds": round(tot_dur, 3),
    "total_synth_seconds": round(tot_synth, 3),
    "rtf": round(tot_synth / max(tot_dur, 1e-6), 4),
    "rss_delta_mb": round(rss1 - rss0, 2),
    "peak_rss_mb": round(proc.memory_info().rss / (1024*1024), 2),
}}))
"""
    env = {**os.environ, "PYTHONPATH": str(ROOT / "TerminalTTS")}
    proc = subprocess.run([str(tts_py), "-c", script], capture_output=True, text=True, check=True, env=env)
    return json.loads(proc.stdout.strip().splitlines()[-1])


def benchmark_stt_cpu(wav_dir: Path, total_audio_s: float, models_to_test: tuple[str, ...] = ("tiny", "base", "small")) -> dict:
    from TerminalSTT.api_v2 import _ensure_ffmpeg_on_path
    _ensure_ffmpeg_on_path()

    stt_results = {}
    for model_id in models_to_test:
        rss_before = _rss_mb()
        t_load = time.perf_counter()
        engine = stt_v2.WhisperEngine(model_id=model_id, device="cpu", compute_type="int8", threads=4)
        load_s = round(time.perf_counter() - t_load, 3)
        service = stt_v2.STTService(engine)

        refs: list[str] = []
        hyps: list[str] = []
        asr_total = 0.0
        wall_total = 0.0
        warnings_count = 0

        for sid, ref_text in BENCH_SENTENCES:
            res = service.transcribe(wav_dir / f"{sid}.wav")
            refs.append(stt_v2.scoring_key(ref_text))
            hyps.append(stt_v2.scoring_key(res["text"]))
            asr_total += res["timing"]["asr_seconds"]
            wall_total += res["timing"]["total_seconds"]
            if res["validation_status"] != "no_warning":
                warnings_count += 1

        stt_results[model_id] = {
            "device": "cpu",
            "compute_type": "int8",
            "load_seconds": load_s,
            "samples": len(BENCH_SENTENCES),
            "audio_seconds": total_audio_s,
            "asr_seconds": round(asr_total, 3),
            "total_seconds": round(wall_total, 3),
            "asr_rtf": round(asr_total / max(total_audio_s, 1e-6), 4),
            "total_rtf": round(wall_total / max(total_audio_s, 1e-6), 4),
            "wer_pct": round(wer(refs, hyps) * 100.0, 2),
            "cer_pct": round(cer(refs, hyps) * 100.0, 2),
            "needs_review_count": warnings_count,
            "rss_after_load_mb": _rss_mb(),
            "rss_delta_mb": round(_rss_mb() - rss_before, 2),
            "samples_detail": [{"ref": r, "hyp": h} for r, h in zip(refs, hyps)],
        }
    return stt_results


async def benchmark_llm_patterns() -> dict:
    if not os.getenv("GEMINI_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
        env_p = ROOT / "TerminalLLM" / "1_single_call" / ".env"
        if env_p.exists():
            for line in env_p.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

    cfg = LLMConfig.from_env()
    if not cfg.gemini_api_key:
        return {"skipped": "No GEMINI_API_KEY/GOOGLE_API_KEY available"}

    gateway = GeminiGateway(cfg)
    patterns = build_default_pattern_registry()
    tools = build_default_registry()
    report: dict = {"model": cfg.gemini_model, "patterns": {}}

    try:
        for pat_name in ("single_call", "routing", "tool_agent"):
            strategy = patterns.get(pat_name)
            rows = []
            for qid, qtext in LLM_BENCH_PROMPTS:
                req = LLMChatRequest(
                    request_id=f"bench-{pat_name}-{qid}",
                    session_id=f"bench-sess-{pat_name}",
                    text=qtext,
                    pattern=pat_name,  # type: ignore[arg-type]
                )
                try:
                    res = await strategy.execute(req, gateway, tools)
                    rows.append(
                        {
                            "id": qid,
                            "status": res.status,
                            "route": res.route,
                            "api_calls": res.usage.api_calls,
                            "input_tokens": res.usage.input_tokens,
                            "output_tokens": res.usage.output_tokens,
                            "latency_ms": res.processing_time_ms,
                            "tools": [t.name for t in res.tool_calls],
                            "tool_success": all(t.success for t in res.tool_calls) if res.tool_calls else None,
                            "answer_preview": res.text[:140],
                        }
                    )
                except Exception as exc:
                    rows.append({"id": qid, "status": "error", "error": str(exc)})
                await asyncio.sleep(0.5)

            ok_rows = [r for r in rows if r.get("status") == "ok"]
            report["patterns"][pat_name] = {
                "total": len(rows),
                "succeeded": len(ok_rows),
                "avg_latency_ms": round(sum(r["latency_ms"] for r in ok_rows) / len(ok_rows), 2) if ok_rows else None,
                "avg_input_tokens": round(sum(r["input_tokens"] for r in ok_rows) / len(ok_rows), 1) if ok_rows else None,
                "avg_output_tokens": round(sum(r["output_tokens"] for r in ok_rows) / len(ok_rows), 1) if ok_rows else None,
                "total_api_calls": sum(r["api_calls"] for r in ok_rows),
                "rows": rows,
            }
    finally:
        await gateway.aclose()
    return report


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="voice_bench_") as tmp:
        wav_dir = Path(tmp)
        print("1) Running Piper TTS benchmark...", flush=True)
        tts_bench = run_tts_subprocess(wav_dir)
        print("2) Running Faster-Whisper CPU INT8 benchmark (tiny, base, small)...", flush=True)
        stt_bench = benchmark_stt_cpu(wav_dir, tts_bench["total_audio_seconds"], ("tiny", "base", "small"))
        print("3) Running Gemini LLM 3-pattern benchmark...", flush=True)
        llm_bench = asyncio.run(benchmark_llm_patterns())

    out = {"tts": tts_bench, "stt_cpu_int8": stt_bench, "llm_patterns": llm_bench}
    out_path = ROOT / "tests" / "benchmark_results.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Benchmark saved -> {out_path}")


if __name__ == "__main__":
    main()
