"""Service schemas re-exported from shared contracts with local fallback."""
from __future__ import annotations

from pathlib import Path
import sys

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from shared.schemas import (  # noqa: E402,F401
    ChatMessage,
    HealthResponse,
    LLMChatRequest,
    LLMChatResponse,
    LLMPattern,
    LLMRoute,
    ModelInfo,
    STTMetadata,
    TokenUsage,
    ToolCallRecord,
)
