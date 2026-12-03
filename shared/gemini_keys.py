"""Helpers for parsing and failing over across multiple Gemini API keys."""
from __future__ import annotations

import os
import re
from typing import Iterable


def parse_gemini_api_keys(
    *,
    primary: str = "",
    keys_csv: str = "",
    fallback: str = "",
) -> tuple[str, ...]:
    """Build an ordered, deduplicated tuple of configured Gemini API keys."""
    candidates: list[str] = []
    if primary and primary.strip():
        candidates.append(primary.strip())
    if keys_csv and keys_csv.strip():
        for part in re.split(r"[,;\s]+", keys_csv.strip()):
            if part.strip():
                candidates.append(part.strip())
    if fallback and fallback.strip():
        candidates.append(fallback.strip())

    seen: set[str] = set()
    unique: list[str] = []
    for k in candidates:
        if k not in seen:
            seen.add(k)
            unique.append(k)
    return tuple(unique)


def resolve_gemini_keys_from_env() -> tuple[str, ...]:
    """Read Gemini keys from GEMINI_API_KEY, GOOGLE_API_KEY, GEMINI_API_KEYS, and GEMINI_FALLBACK_API_KEY."""
    primary = os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()
    extra = os.getenv("GEMINI_API_KEYS", "").strip()
    fallback = os.getenv("GEMINI_FALLBACK_API_KEY", "").strip()
    return parse_gemini_api_keys(primary=primary, keys_csv=extra, fallback=fallback)


def normalize_key_pool(primary: str = "", configured: Iterable[str] = ()) -> tuple[str, ...]:
    """Combine explicit config tuple and single primary key for backward-compatible configs."""
    return parse_gemini_api_keys(primary=primary, keys_csv=",".join(configured or ()))
