"""Engine-agnostic TTS abstraction and Piper ONNX CPU implementation."""
from __future__ import annotations

from abc import ABC, abstractmethod
import inspect
import io
import logging
from pathlib import Path
import threading
import wave

try:
    from .config import TTSConfig
except ImportError:
    from config import TTSConfig

logger = logging.getLogger("tts.engine")

_PIPER_VOICES_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
_MANA_PIPER_BASE = "https://huggingface.co/MahtaFetrat/Mana-Persian-Piper/resolve/main"
KNOWN_PIPER_VOICES: dict[str, tuple[str, str]] = {
    "fa_IR-gyro-medium": (
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/gyro/medium/fa_IR-gyro-medium.onnx",
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/gyro/medium/fa_IR-gyro-medium.onnx.json",
    ),
    "fa_IR-mana-medium": (
        f"{_MANA_PIPER_BASE}/fa_IR-mana-medium.onnx",
        f"{_MANA_PIPER_BASE}/fa_IR-mana-medium.onnx.json",
    ),
    "fa_IR-amir-medium": (
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/amir/medium/fa_IR-amir-medium.onnx",
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/amir/medium/fa_IR-amir-medium.onnx.json",
    ),
    "fa_IR-ganji-medium": (
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/ganji/medium/fa_IR-ganji-medium.onnx",
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/ganji/medium/fa_IR-ganji-medium.onnx.json",
    ),
    "fa_IR-ganji_adabi-medium": (
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/ganji_adabi/medium/fa_IR-ganji_adabi-medium.onnx",
        f"{_PIPER_VOICES_BASE}/fa/fa_IR/ganji_adabi/medium/fa_IR-ganji_adabi-medium.onnx.json",
    ),
}

VOICE_ALIASES: dict[str, str] = {
    "male": "fa_IR-gyro-medium",
    "female": "fa_IR-mana-medium",
}


def resolve_voice_name(voice: str | None, default_voice: str) -> str:
    raw = (voice or "").strip()
    if not raw:
        raw = default_voice
    return VOICE_ALIASES.get(raw.lower(), raw)


class BaseTTSEngine(ABC):
    provider: str
    model_name: str
    device: str
    compute_type: str

    @abstractmethod
    def synthesize_wav(self, text: str, speed: float = 1.0, voice: str | None = None) -> tuple[bytes, float]:
        """Synthesize WAV bytes and return (wav_bytes, duration_seconds)."""

    def is_ready(self) -> bool:
        return True


def ensure_piper_model_files(models_dir: Path, voice_name: str, auto_download: bool = True) -> tuple[Path, Path]:
    models_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = models_dir / f"{voice_name}.onnx"
    json_path = models_dir / f"{voice_name}.onnx.json"
    if onnx_path.is_file() and json_path.is_file():
        return onnx_path, json_path

    if not auto_download:
        raise FileNotFoundError(f"Piper voice files not found for {voice_name} in {models_dir}")
    if voice_name not in KNOWN_PIPER_VOICES:
        raise FileNotFoundError(
            f"Unknown Piper voice '{voice_name}'. Place {voice_name}.onnx and .onnx.json in {models_dir}."
        )

    import httpx

    onnx_url, json_url = KNOWN_PIPER_VOICES[voice_name]
    logger.info("Downloading Piper voice '%s' to %s ...", voice_name, models_dir)
    with httpx.Client(follow_redirects=True, timeout=180.0) as client:
        for url, target in ((json_url, json_path), (onnx_url, onnx_path)):
            tmp = target.with_suffix(target.suffix + ".part")
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 128):
                        f.write(chunk)
            tmp.replace(target)
    return onnx_path, json_path


class PiperTTSEngine(BaseTTSEngine):
    provider = "piper"
    device = "cpu"
    compute_type = "onnx"

    def __init__(self, models_dir: Path, voice_name: str, auto_download: bool = True):
        self.models_dir = models_dir
        self.auto_download = auto_download
        self.model_name = resolve_voice_name(voice_name, "fa_IR-gyro-medium")
        self._lock = threading.Lock()
        self._voices: dict[str, object] = {}
        self._has_syn_config = False
        self._get_or_load_voice(self.model_name)

    def _get_or_load_voice(self, resolved_name: str):
        from piper import PiperVoice  # type: ignore

        if resolved_name in self._voices:
            return self._voices[resolved_name]
        onnx_path, json_path = ensure_piper_model_files(
            self.models_dir, resolved_name, auto_download=self.auto_download
        )
        loaded = PiperVoice.load(str(onnx_path), config_path=str(json_path), use_cuda=False)
        self._has_syn_config = "syn_config" in inspect.signature(loaded.synthesize_wav).parameters
        self._voices[resolved_name] = loaded
        return loaded

    def synthesize_wav(self, text: str, speed: float = 1.0, voice: str | None = None) -> tuple[bytes, float]:
        resolved = resolve_voice_name(voice, self.model_name)
        length_scale = round(1.0 / max(0.5, min(2.0, speed)), 3)
        buf = io.BytesIO()
        with self._lock:
            piper_voice = self._get_or_load_voice(resolved)
            with wave.open(buf, "wb") as wav_file:
                if self._has_syn_config:
                    from piper.config import SynthesisConfig  # type: ignore
                    syn_cfg = SynthesisConfig(length_scale=length_scale)
                    piper_voice.synthesize_wav(text, wav_file, syn_config=syn_cfg)
                else:
                    sig = inspect.signature(piper_voice.synthesize_wav).parameters
                    if "length_scale" in sig:
                        piper_voice.synthesize_wav(text, wav_file, length_scale=length_scale)
                    else:
                        piper_voice.synthesize_wav(text, wav_file)

        wav_bytes = buf.getvalue()
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate() or 22050
            duration = round(frames / float(rate), 3)
        return wav_bytes, duration


def create_tts_engine(cfg: TTSConfig) -> BaseTTSEngine:
    if cfg.engine == "piper":
        return PiperTTSEngine(cfg.models_dir, cfg.voice, auto_download=cfg.auto_download)
    raise ValueError(f"Unsupported TTS_ENGINE: {cfg.engine}")
