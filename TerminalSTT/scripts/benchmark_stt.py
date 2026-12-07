"""Evaluate a held-out JSONL manifest against one or more beam sizes."""
import argparse
import json
from pathlib import Path
import platform
import sys
import time
from importlib.metadata import version

from jiwer import wer, cer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stt_v2 import WhisperEngine, STTService, scoring_key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="JSONL records: audio, text; audio relative to manifest")
    parser.add_argument("--model", default="small")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--compute", default=None)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--beams", type=int, nargs="+", default=[5, 3])
    parser.add_argument("--vad-threshold", type=float, default=0.5)
    parser.add_argument("--confidence-threshold", type=float, default=0.75)
    parser.add_argument("--no-preprocess", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file; previous benchmarks are not overwritten")
    rows = [json.loads(line) for line in args.manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows or any(not scoring_key(row["text"]) for row in rows):
        parser.error("Manifest must have nonempty reference transcripts")
    if len(set(args.beams)) != len(args.beams) or any(not 1 <= beam <= 10 for beam in args.beams):
        parser.error("Beam sizes must be unique integers from 1 to 10")
    compute = args.compute or ("int8" if args.device == "cpu" else "float16")
    engine = WhisperEngine(args.model, args.device, compute, args.threads,
                           beam_size=args.beams[0], vad_threshold=args.vad_threshold)
    service = STTService(engine, preprocess=not args.no_preprocess,
                         confidence_threshold=args.confidence_threshold)
    report = {"model": args.model, "device": args.device, "compute": compute,
              "threads": args.threads, "vad_threshold": args.vad_threshold,
              "confidence_threshold": args.confidence_threshold,
              "preprocessing": not args.no_preprocess, "platform": platform.platform(),
              "faster_whisper": version("faster-whisper"), "model_load_seconds": engine.load_seconds,
              "scoring": "scoring_key; corpus WER/CER", "profiles": {}}
    for beam in args.beams:
        engine.beam_size = beam
        # Warm up on the same first recording, excluded from measurements.
        service.transcribe(args.manifest.parent / rows[0]["audio"])
        details = []
        for row in rows:
            result = service.transcribe(args.manifest.parent / row["audio"])
            details.append({"id": row.get("id", row["audio"]), "ref": row["text"],
                            "hyp": result["text"], "raw": result["raw_text"],
                            "duration": result["audio_seconds"], "timing": result["timing"],
                            "validation_status": result["validation_status"], "warnings": result["warnings"]})
        refs = [scoring_key(row["ref"]) for row in details]
        hyps = [scoring_key(row["hyp"]) for row in details]
        duration = sum(row["duration"] for row in details)
        report["profiles"][str(beam)] = {
            "samples": len(details), "audio_seconds": duration,
            "wer_pct": 100 * wer(refs, hyps), "cer_pct": 100 * cer(refs, hyps),
            "total_rtf": sum(row["timing"]["total_seconds"] for row in details) / duration,
            "asr_rtf": sum(row["timing"]["asr_seconds"] for row in details) / duration,
            "needs_review": sum(row["validation_status"] == "needs_review" for row in details),
            "no_transcript": sum(row["validation_status"] == "no_transcript" for row in details),
            "details": details}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
    print("Benchmark saved:", args.output)


if __name__ == "__main__":
    main()
