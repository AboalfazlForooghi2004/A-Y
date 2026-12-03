"""Clean LLM markdown output into natural spoken text for TTS."""
from __future__ import annotations

import re

_CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_HEADER_RE = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
_BULLET_RE = re.compile(r"^\s*[-*•]\s+", re.MULTILINE)
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:\-|]+\|?\s*$", re.MULTILINE)


def format_for_speech(text: str) -> str:
    if not text:
        return ""
    cleaned = _CODE_BLOCK_RE.sub(" ", text)
    cleaned = _LINK_RE.sub(r"\1", cleaned)
    cleaned = _INLINE_CODE_RE.sub(r"\1", cleaned)
    cleaned = _HEADER_RE.sub("", cleaned)
    cleaned = _BULLET_RE.sub("", cleaned)
    cleaned = _TABLE_SEP_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("|", "، ")
    cleaned = re.sub(r"[*_~]+", "", cleaned)
    cleaned = re.sub(r"\s*\n+\s*", "، ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" ،")
