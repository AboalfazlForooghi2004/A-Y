"""Helper script to pre-download a Persian Piper ONNX model for offline/Docker use."""
from __future__ import annotations

import argparse
from pathlib import Path

from TerminalTTS.config import TTSConfig
from TerminalTTS.engine import KNOWN_PIPER_VOICES, ensure_piper_model_files


def main() -> None:
    cfg = TTSConfig.from_env()
    parser = argparse.ArgumentParser(description="Download Piper Persian voice model")
    parser.add_argument("--voice", default=cfg.voice, choices=list(KNOWN_PIPER_VOICES.keys()))
    parser.add_argument("--dir", type=Path, default=cfg.models_dir)
    args = parser.parse_args()
    onnx_p, json_p = ensure_piper_model_files(args.dir, args.voice, auto_download=True)
    print(f"Downloaded: {onnx_p} ({onnx_p.stat().st_size} bytes), {json_p}")


if __name__ == "__main__":
    main()
