"""Local Persian STT service; the ASR engine can be replaced without changing the API."""
from __future__ import annotations

import io
import math
import os
import re
import subprocess
import threading
import time
import unicodedata
import wave
from itertools import groupby
from pathlib import Path

import httpx
import numpy as np
from scipy.signal import butter, sosfilt

SAMPLE_RATE = 16000
MAX_SECONDS = 120
MAX_BYTES = 20 * 1024 * 1024
CONFIDENCE_THRESHOLD = 0.75
DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
SPEECH_HIGHPASS_HZ = 70
QUIET_RMS = 0.10
MIN_RMS = 0.002


def decode(path: str | Path, *, highpass_hz: int | None = None) -> np.ndarray:
    """Decode the first stream to 16 kHz mono float32 PCM, optionally filtering rumble."""
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError("Audio must be a nonempty file of at most 20 MiB")
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-vn"]
    if highpass_hz is not None:
        command.extend(["-af", f"aformat=sample_fmts=flt:sample_rates={SAMPLE_RATE}:channel_layouts=mono,"
                               f"highpass=f={highpass_hz}:p=2"])
    command.extend(["-ac", "1", "-ar", str(SAMPLE_RATE),
                    "-t", str(MAX_SECONDS + 1), "-f", "f32le", "pipe:1"])
    try:
        p = subprocess.run(command, capture_output=True, check=True, timeout=30)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Cannot decode audio") from exc
    audio = np.frombuffer(p.stdout, dtype="<f4").copy()
    if not 0 < len(audio) <= SAMPLE_RATE * MAX_SECONDS or not np.isfinite(audio).all():
        raise ValueError("Audio must contain 0–120 seconds of finite samples")
    return audio


def frame_rms_percentiles(audio: np.ndarray) -> tuple[float, float]:
    frame_length = SAMPLE_RATE // 50  # 20 ms RMS frames.
    complete_samples = len(audio) // frame_length * frame_length
    frames = audio[:complete_samples].reshape(-1, frame_length) if complete_samples else audio.reshape(1, -1)
    levels = np.sqrt(np.mean(np.square(frames, dtype=np.float64), axis=1))
    quiet, loud = np.quantile(levels, (0.20, 0.90))
    return float(quiet), float(loud)


def highpass_pcm(audio: np.ndarray, hz: int = SPEECH_HIGHPASS_HZ) -> np.ndarray:
    """Filter decoded PCM in memory; same two-pole Butterworth design as FFmpeg."""
    sos = butter(2, hz, btype="highpass", fs=SAMPLE_RATE, output="sos")
    return sosfilt(sos, audio).astype(np.float32)


def speech_gain(audio: np.ndarray) -> float:
    """Boost quiet, varying audio conservatively while preserving peak headroom."""
    quiet, loud = frame_rms_percentiles(audio)
    peak = float(np.max(np.abs(audio)))
    headroom = 0.98 / peak if peak else 1.0
    if loud < MIN_RMS or loud < 2 * quiet:
        # Near-silence and roughly stationary noise should not be amplified.
        return min(1.0, headroom)
    boost = min(4.0, max(1.0, QUIET_RMS / loud))
    return min(boost, headroom)


def normalize(text: str) -> str:
    """Minimal safe display normalization: do not infer numbers, units or dates."""
    text = unicodedata.normalize("NFC", text).translate(str.maketrans("يك", "یک")).translate(DIGIT_MAP)
    return " ".join(text.split())


def scoring_key(text: str) -> str:
    text = normalize(text).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    text = text.replace("\u200c", " ")
    return " ".join("".join(" " if unicodedata.category(c).startswith("P") else c
                              for c in text if not unicodedata.category(c).startswith("M")).split())


def validate_transcription(text, words, threshold=CONFIDENCE_THRESHOLD):
    """Heuristic warning only; no_warning does not guarantee correctness."""
    normalized = " ".join(text.translate(DIGIT_MAP).split())
    warnings = []
    low_confidence_words = [
        {"word": w["word"], "probability": round(w["probability"], 4)}
        for w in words if w["probability"] < threshold
    ]
    if low_confidence_words:
        warnings.append("low_word_confidence")
    tokens = re.findall(r"\w+", normalized)
    max_token_run = max((len(list(g)) for _, g in groupby(tokens)), default=0)
    if max_token_run >= 4:
        warnings.append("consecutive_repetition")
    ambiguous_numbers = re.findall(r"\d+[,،]\s+\d+|\b\d+\.\d{3}\b", normalized)
    if ambiguous_numbers:
        warnings.append("ambiguous_numeric_format")
    if normalized and not words:
        warnings.append("confidence_unavailable")
    status = "no_transcript" if not normalized else ("needs_review" if warnings else "no_warning")
    return {"text": normalized, "raw_text": text, "validation_status": status,
            "warnings": warnings, "low_confidence_words": low_confidence_words,
            "ambiguous_numbers": ambiguous_numbers, "max_token_run": max_token_run}


class WhisperEngine:
    provider = "faster-whisper"

    def __init__(self, model_id="turbo", device="cuda", compute_type="float16", threads=4,
                 *, beam_size=5, vad_threshold=0.5):
        from faster_whisper import WhisperModel
        if not 1 <= beam_size <= 10 or not 0 < vad_threshold < 1:
            raise ValueError("Invalid STT beam size or VAD threshold")
        self.beam_size, self.vad_threshold = beam_size, vad_threshold
        self.model_id, self.device, self.compute_type = model_id, device, compute_type
        start = time.perf_counter()
        self.model = WhisperModel(model_id, device=device, compute_type=compute_type,
                                  cpu_threads=threads, num_workers=1)
        self.load_seconds = time.perf_counter() - start

    def recognize(self, audio):
        segments, _ = self.model.transcribe(audio, language="fa", task="transcribe",
                                            beam_size=self.beam_size, temperature=0.0,
                                            condition_on_previous_text=False,
                                            vad_filter=True,
                                            vad_parameters={"threshold": self.vad_threshold,
                                                            "min_silence_duration_ms": 500,
                                                            "speech_pad_ms": 400},
                                            word_timestamps=True)
        # Inference is lazy: consume the iterator before stopping the timer.
        rows = [{"start": round(s.start, 3), "end": round(s.end, 3),
                 "text": s.text.strip(), "avg_logprob": float(s.avg_logprob),
                 "no_speech_prob": float(s.no_speech_prob),
                 "compression_ratio": float(s.compression_ratio),
                 "words": [{"word": w.word.strip(), "start": round(w.start, 3),
                            "end": round(w.end, 3), "probability": float(w.probability)}
                           for w in (s.words or [])]} for s in segments]
        return " ".join(r["text"] for r in rows).strip(), rows


class GroqWhisperEngine:
    """Hosted Whisper STT backend via Groq OpenAI-compatible audio transcriptions API."""

    provider = "groq"
    URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def __init__(self, api_key: str, model_id: str = "whisper-large-v3-turbo", timeout_s: float = 30.0):
        if not api_key:
            raise ValueError("GROQ_API_KEY is required when STT_ENGINE=groq")
        self.api_key = api_key
        self.model_id = model_id
        self.device = "cloud"
        self.compute_type = "api"
        self.timeout_s = timeout_s
        self.load_seconds = 0.0

    @staticmethod
    def _pcm_to_wav_bytes(audio: np.ndarray) -> bytes:
        clipped = np.clip(audio, -1.0, 1.0)
        pcm16 = (clipped * 32767.0).astype("<i2")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(pcm16.tobytes())
        return buf.getvalue()

    def recognize(self, audio: np.ndarray) -> tuple[str, list[dict]]:
        wav_bytes = self._pcm_to_wav_bytes(audio)
        resp = httpx.post(
            self.URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            files={"file": ("audio.wav", wav_bytes, "audio/wav")},
            data={
                "model": self.model_id,
                "language": "fa",
                "temperature": "0",
                "response_format": "verbose_json",
                "timestamp_granularities[]": ["word", "segment"],
            },
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_words = payload.get("words") or []
        raw_segments = payload.get("segments") or []

        rows = []
        for seg in raw_segments:
            s_start = float(seg.get("start", 0.0) or 0.0)
            s_end = float(seg.get("end", 0.0) or 0.0)
            avg_lp = float(seg.get("avg_logprob", -0.2) or -0.2)
            # Groq verbose_json does not emit per-word probabilities; derive segment-level proxy
            seg_prob = round(min(1.0, max(0.0, math.exp(avg_lp))), 4)
            seg_words = [
                {
                    "word": str(w.get("word", "")).strip(),
                    "start": round(float(w.get("start", 0.0) or 0.0), 3),
                    "end": round(float(w.get("end", 0.0) or 0.0), 3),
                    "probability": float(w.get("probability", seg_prob)),
                }
                for w in raw_words
                if float(w.get("start", 0.0) or 0.0) >= s_start - 0.05
                and float(w.get("end", 0.0) or 0.0) <= s_end + 0.05
            ]
            rows.append(
                {
                    "start": round(s_start, 3),
                    "end": round(s_end, 3),
                    "text": str(seg.get("text", "")).strip(),
                    "avg_logprob": avg_lp,
                    "no_speech_prob": float(seg.get("no_speech_prob", 0.0) or 0.0),
                    "compression_ratio": float(seg.get("compression_ratio", 1.0) or 1.0),
                    "words": seg_words,
                }
            )

        text = str(payload.get("text", "")).strip()
        if not rows and text:
            rows = [
                {
                    "start": 0.0,
                    "end": round(len(audio) / SAMPLE_RATE, 3),
                    "text": text,
                    "avg_logprob": -0.2,
                    "no_speech_prob": 0.0,
                    "compression_ratio": 1.0,
                    "words": [
                        {
                            "word": str(w.get("word", "")).strip(),
                            "start": round(float(w.get("start", 0.0) or 0.0), 3),
                            "end": round(float(w.get("end", 0.0) or 0.0), 3),
                            "probability": float(w.get("probability", 0.85)),
                        }
                        for w in raw_words
                    ],
                }
            ]
        return text, rows


class STTService:
    def __init__(self, engine, *, preprocess=True, confidence_threshold=CONFIDENCE_THRESHOLD):
        if not 0 <= confidence_threshold <= 1:
            raise ValueError("STT confidence threshold must be between 0 and 1")
        self.confidence_threshold = confidence_threshold
        self.engine = engine
        self.preprocess = preprocess
        self.lock = threading.Lock()

    def transcribe(self, path, *, debug=False):
        """Transcribe once; optionally expose measurements from the same execution."""
        start = time.perf_counter()
        audio = decode(path)
        decoded = time.perf_counter()
        highpass_hz = None
        gain = 1.0
        if self.preprocess and MIN_RMS <= frame_rms_percentiles(audio)[1] < QUIET_RMS:
            highpass_hz = SPEECH_HIGHPASS_HZ
            audio = highpass_pcm(audio, highpass_hz)
            gain = speech_gain(audio)
            if gain != 1.0:
                audio *= gain
        prepared = time.perf_counter()
        seconds = len(audio) / SAMPLE_RATE
        # Only exact digital silence is skipped: quiet speech is not discarded.
        silence_skipped = not bool(np.any(audio))
        if silence_skipped:
            begun = ended = prepared
            raw, segments = "", []
        else:
            with self.lock:
                begun = time.perf_counter()
                raw, segments = self.engine.recognize(audio)
                ended = time.perf_counter()
        # Preserve V1 output and normalization semantics.
        normalize_started = time.perf_counter()
        text = normalize(raw)
        normalized = time.perf_counter()
        words = [w for segment in segments for w in segment.get("words", [])]
        validation = validate_transcription(raw, words, threshold=self.confidence_threshold)
        validation.pop("text")
        validation.pop("raw_text")
        validated = time.perf_counter()
        elapsed = validated - start
        result = {"text": text, "raw_text": raw, "language": "fa",
                  "status": "ok" if text else "no_speech", "model": self.engine.model_id,
                  "device": self.engine.device, "compute_type": self.engine.compute_type,
                  "audio_seconds": round(seconds, 4), "segments": segments,
                  **validation,
                  "timing": {"decode_seconds": round(decoded-start, 4),
                             "preprocess_seconds": round(prepared-decoded, 4),
                             "queue_seconds": round(begun-prepared, 4),
                             "asr_seconds": round(ended-begun, 4),
                             "total_seconds": round(elapsed, 4),
                             "rtf": round((ended-begun)/seconds, 4),
                             "total_rtf": round(elapsed/seconds, 4)}}
        if debug:
            # Measurements describe the exact PCM array consumed by recognize().
            # The diagnostic work below is outside the normal processing timer.
            probabilities = [float(w["probability"]) for w in words]
            result["debug"] = {
                "input": {"filename": Path(path).name, "bytes": Path(path).stat().st_size},
                "preprocessing": {"sample_rate_hz": SAMPLE_RATE, "channels": 1,
                                  "dtype": str(audio.dtype), "samples": int(audio.size),
                                  "enabled": self.preprocess, "highpass_hz": highpass_hz,
                                  "gain_db": round(20 * math.log10(gain), 2),
                                  "peak": float(np.max(np.abs(audio))),
                                  "rms": float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))},
                "asr": {"segment_count": len(segments), "word_count": len(words),
                        "silence_skipped": silence_skipped,
                        "mean_word_probability": (sum(probabilities) / len(probabilities)
                                                  if probabilities else None),
                        "min_word_probability": min(probabilities) if probabilities else None},
                "normalization": {"changed": text != raw},
                "validation": {"confidence_threshold": self.confidence_threshold},
                "stage_seconds": {"preprocessing": round(prepared-start, 6),
                                  "queue": round(begun-prepared, 6),
                                  "asr_including_vad_and_word_alignment": round(ended-begun, 6),
                                  "normalization": round(normalized-normalize_started, 6),
                                  "validation_and_word_collection": round(validated-normalized, 6)}
            }
        return result


def configured_service():
    engine_kind = os.getenv("STT_ENGINE", "faster-whisper").strip().lower()
    preprocess = os.getenv("STT_AUDIO_PREPROCESS", "true").strip().lower() in {"1", "true", "yes", "on"}
    confidence_threshold = float(os.getenv("STT_CONFIDENCE_THRESHOLD", "0.75"))
    if not 0 <= confidence_threshold <= 1:
        raise ValueError("STT confidence threshold must be between 0 and 1")
    if engine_kind == "groq":
        api_key = os.getenv("GROQ_API_KEY", "").strip()
        model_id = os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo").strip() or "whisper-large-v3-turbo"
        timeout_s = float(os.getenv("GROQ_STT_TIMEOUT_SECONDS", "30"))
        return STTService(GroqWhisperEngine(api_key=api_key, model_id=model_id, timeout_s=timeout_s),
                          preprocess=preprocess, confidence_threshold=confidence_threshold)
    if engine_kind != "faster-whisper":
        raise ValueError("STT_ENGINE must be faster-whisper or groq")
    device = os.getenv("STT_DEVICE", "cpu")
    engine = WhisperEngine(os.getenv("STT_MODEL", "turbo" if device == "cuda" else "small"),
                           device, os.getenv("STT_COMPUTE", "float16" if device == "cuda" else "int8"),
                           threads=int(os.getenv("STT_THREADS", "4")),
                           beam_size=int(os.getenv("STT_BEAM_SIZE", "5")),
                           vad_threshold=float(os.getenv("STT_VAD_THRESHOLD", "0.5")))
    return STTService(engine, preprocess=preprocess, confidence_threshold=confidence_threshold)
