"""Standalone configuration for TerminalTTS."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

_TTS_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _TTS_DIR.parent

load_dotenv(_ROOT_DIR / ".env", override=False)
load_dotenv(_TTS_DIR / ".env", override=True)


@dataclass(frozen=True)
class TTSConfig:
    host: str
    port: int
    engine: str
    voice: str
    models_dir: Path
    speed: float
    auto_download: bool
    api_token: str
    log_level: str

    @classmethod
    def from_env(cls) -> "TTSConfig":
        raw_dir = os.getenv("TTS_MODELS_DIR", "").strip() or str(_TTS_DIR / "models")
        models_path = Path(raw_dir)
        if not models_path.is_absolute():
            # A root-relative TerminalTTS/models path must work before the directory exists.
            if models_path.parts[:1] == (_TTS_DIR.name,) or (_ROOT_DIR / models_path).exists():
                models_path = _ROOT_DIR / models_path
            else:
                models_path = _TTS_DIR / models_path
        return cls(
            host=os.getenv("TTS_HOST", "127.0.0.1"),
            port=int(os.getenv("TTS_PORT", "8003")),
            engine=os.getenv("TTS_ENGINE", "piper").strip().lower() or "piper",
            voice=os.getenv("TTS_VOICE", "fa_IR-gyro-medium").strip() or "fa_IR-gyro-medium",
            models_dir=models_path,
            speed=float(os.getenv("TTS_SPEED", "1.0")),
            auto_download=os.getenv("TTS_AUTO_DOWNLOAD", "true").strip().lower() in ("1", "true", "yes"),
            api_token=os.getenv("TTS_API_TOKEN", "").strip(),
            log_level=os.getenv("TTS_LOG_LEVEL", os.getenv("ORCHESTRATOR_LOG_LEVEL", "INFO")),
        )
