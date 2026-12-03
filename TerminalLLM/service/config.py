"""Environment-based configuration for TerminalLLM service."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent
_SERVICE_DIR = Path(__file__).resolve().parent

import sys  # noqa: E402
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from shared.gemini_keys import resolve_gemini_keys_from_env  # noqa: E402
from shared.openai_fallback import resolve_backup_gateway_from_env  # noqa: E402

# Load root .env if present; do not override explicitly passed env vars
load_dotenv(_ROOT_DIR / ".env", override=False)


@dataclass(frozen=True)
class LLMConfig:
    host: str
    port: int
    provider: str
    gemini_api_key: str
    gemini_model: str
    timeout_seconds: float
    max_retries: int
    default_pattern: str
    api_token: str
    log_level: str
    gemini_api_keys: tuple[str, ...] = ()
    backup_base_url: str = ""
    backup_api_key: str = ""
    backup_models: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "LLMConfig":
        default_pat = os.getenv("LLM_DEFAULT_PATTERN", "single_call").strip() or "single_call"
        if default_pat not in ("single_call", "routing", "tool_agent"):
            default_pat = "single_call"
        keys = resolve_gemini_keys_from_env()
        api_key = keys[0] if keys else ""
        backup = resolve_backup_gateway_from_env()
        return cls(
            host=os.getenv("LLM_HOST", "127.0.0.1"),
            port=int(os.getenv("LLM_PORT", "8002")),
            provider=os.getenv("LLM_PROVIDER", "gemini").strip() or "gemini",
            gemini_api_key=api_key,
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
            timeout_seconds=float(os.getenv("GEMINI_TIMEOUT_SECONDS", "30")),
            max_retries=int(os.getenv("GEMINI_MAX_RETRIES", "2")),
            default_pattern=default_pat,
            api_token=os.getenv("LLM_API_TOKEN", "").strip(),
            log_level=os.getenv("ORCHESTRATOR_LOG_LEVEL", "INFO"),
            gemini_api_keys=keys,
            backup_base_url=backup.base_url,
            backup_api_key=backup.api_key,
            backup_models=backup.models,
        )
