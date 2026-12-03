"""Environment configuration for Orchestrator (Location Transparency)."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

from shared.gemini_keys import resolve_gemini_keys_from_env
from shared.openai_fallback import resolve_backup_gateway_from_env

_ORCH_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _ORCH_DIR.parent

load_dotenv(_ROOT_DIR / ".env", override=False)


@dataclass(frozen=True)
class OrchestratorConfig:
    host: str
    port: int
    log_level: str
    session_db_path: Path
    session_max_history_turns: int
    session_ttl_seconds: int
    audio_cache_ttl_seconds: int
    stt_url: str
    llm_url: str
    tts_url: str
    tts_fallback_url: str
    tts_fallback_enabled: bool
    stt_timeout_seconds: float
    llm_timeout_seconds: float
    tts_timeout_seconds: float
    stt_api_token: str
    llm_api_token: str
    tts_api_token: str
    default_llm_pattern: str
    gemini_api_key: str
    gemini_model: str
    default_tts_voice: str
    gemini_api_keys: tuple[str, ...] = ()
    backup_base_url: str = ""
    backup_api_key: str = ""
    backup_models: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "OrchestratorConfig":
        raw_db = os.getenv("SESSION_DB_PATH", str(_ORCH_DIR / "sessions.db")).strip()
        db_path = Path(raw_db)
        if not db_path.is_absolute():
            db_path = _ROOT_DIR / db_path
        default_pat = os.getenv("LLM_DEFAULT_PATTERN", "single_call").strip() or "single_call"
        if default_pat not in ("single_call", "routing", "tool_agent"):
            default_pat = "single_call"
        keys = resolve_gemini_keys_from_env()
        api_key = keys[0] if keys else ""
        backup = resolve_backup_gateway_from_env()
        return cls(
            host=os.getenv("ORCHESTRATOR_HOST", "127.0.0.1"),
            port=int(os.getenv("ORCHESTRATOR_PORT", "8000")),
            log_level=os.getenv("ORCHESTRATOR_LOG_LEVEL", "INFO"),
            session_db_path=db_path,
            session_max_history_turns=int(os.getenv("SESSION_MAX_HISTORY_TURNS", "10")),
            session_ttl_seconds=int(os.getenv("SESSION_TTL_SECONDS", "3600")),
            audio_cache_ttl_seconds=int(os.getenv("AUDIO_CACHE_TTL_SECONDS", "300")),
            stt_url=os.getenv("STT_URL", "http://127.0.0.1:8001").rstrip("/"),
            llm_url=os.getenv("LLM_URL", "http://127.0.0.1:8002").rstrip("/"),
            tts_url=os.getenv("TTS_URL", "http://127.0.0.1:8003").rstrip("/"),
            tts_fallback_url=os.getenv("TTS_FALLBACK_URL", "http://127.0.0.1:8013").rstrip("/"),
            tts_fallback_enabled=os.getenv("TTS_FALLBACK_ENABLED", "false").strip().lower() in ("1", "true", "yes"),
            stt_timeout_seconds=float(os.getenv("STT_TIMEOUT_SECONDS", "60")),
            llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "45")),
            tts_timeout_seconds=float(os.getenv("TTS_TIMEOUT_SECONDS", "30")),
            stt_api_token=os.getenv("STT_API_TOKEN", "").strip(),
            llm_api_token=os.getenv("LLM_API_TOKEN", "").strip(),
            tts_api_token=os.getenv("TTS_API_TOKEN", "").strip(),
            default_llm_pattern=default_pat,
            gemini_api_key=api_key,
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip() or "gemini-3.1-flash-lite",
            default_tts_voice=os.getenv("TTS_DEFAULT_VOICE", "male").strip() or "male",
            gemini_api_keys=keys,
            backup_base_url=backup.base_url,
            backup_api_key=backup.api_key,
            backup_models=backup.models,
        )
