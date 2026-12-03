"""Local Persian STT service; the ASR engine can be replaced without changing the API."""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
import unicodedata
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
MAX_SECONDS = 120
MAX_BYTES = 20 * 1024 * 1024


def decode(path: str | Path) -> np.ndarray:
    """Decode the first audio stream to mono 16 kHz float32 PCM, without gain changes."""
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError("Audio must be a nonempty file of at most 20 MiB")
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
               "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
               "-t", str(MAX_SECONDS + 1), "-f", "f32le", "pipe:1"]
    try:
        p = subprocess.run(command, capture_output=True, check=True, timeout=30)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Cannot decode audio") from exc
    audio = np.frombuffer(p.stdout, dtype="<f4").copy()
    if not 0 < len(audio) <= SAMPLE_RATE * MAX_SECONDS or not np.isfinite(audio).all():
        raise ValueError("Audio must contain 0–120 seconds of finite samples")
    return audio


def normalize(text: str) -> str:
    """Minimal safe display normalization: do not infer numbers, units or dates."""
    text = unicodedata.normalize("NFC", text).translate(str.maketrans("يك", "یک"))
    return " ".join(text.split())


def scoring_key(text: str) -> str:
    text = normalize(text).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    text = text.replace("\u200c", " ")
    return " ".join("".join(" " if unicodedata.category(c).startswith("P") else c
                              for c in text if not unicodedata.category(c).startswith("M")).split())


class WhisperEngine:
    def __init__(self, model_id="turbo", device="cuda", compute_type="float16", threads=4):
        from faster_whisper import WhisperModel
        self.model_id, self.device, self.compute_type = model_id, device, compute_type
        start = time.perf_counter()
        self.model = WhisperModel(model_id, device=device, compute_type=compute_type,
                                  cpu_threads=threads, num_workers=1)
        self.load_seconds = time.perf_counter() - start

    def recognize(self, audio):
        segments, _ = self.model.transcribe(audio, language="fa", task="transcribe",
                                            beam_size=5, temperature=0.0,
                                            condition_on_previous_text=False,
                                            vad_filter=True,
                                            vad_parameters={"min_silence_duration_ms": 500,
                                                            "speech_pad_ms": 400})
        # Inference is lazy: consume the iterator before stopping the timer.
        rows = [{"start": round(s.start, 3), "end": round(s.end, 3),
                 "text": s.text.strip()} for s in segments]
        return " ".join(r["text"] for r in rows).strip(), rows


class STTService:
    def __init__(self, engine):
        self.engine = engine
        self.lock = threading.Lock()

    def transcribe(self, path):
        start = time.perf_counter()
        audio = decode(path)
        decoded = time.perf_counter()
        seconds = len(audio) / SAMPLE_RATE
        with self.lock:
            begun = time.perf_counter()
            raw, segments = self.engine.recognize(audio)
            ended = time.perf_counter()
        text = normalize(raw)
        elapsed = time.perf_counter() - start
        return {"text": text, "raw_text": raw, "language": "fa",
                "status": "ok" if text else "no_speech", "model": self.engine.model_id,
                "device": self.engine.device, "compute_type": self.engine.compute_type,
                "audio_seconds": round(seconds, 4), "segments": segments,
                "timing": {"decode_seconds": round(decoded-start, 4),
                           "queue_seconds": round(begun-decoded, 4),
                           "asr_seconds": round(ended-begun, 4),
                           "total_seconds": round(elapsed, 4),
                           "rtf": round((ended-begun)/seconds, 4)}}


def configured_service():
    device = os.getenv("STT_DEVICE", "cpu")
    engine = WhisperEngine(os.getenv("STT_MODEL", "turbo" if device == "cuda" else "small"),
                           device, os.getenv("STT_COMPUTE", "float16" if device == "cuda" else "int8"))
    return STTService(engine)
