import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile

import numpy as np
from fastapi.testclient import TestClient

from stt_v2 import GroqWhisperEngine, STTService, normalize, speech_gain, validate_transcription
from api_v2 import create_app
from llm_client_v2 import build_llm_payload


class FakeEngine:
    model_id = "test-fake"
    device = "cpu"
    compute_type = "test"

    def recognize(self, audio):
        return "سلام دنیا", [{
            "start": 0.0, "end": 0.5, "text": "سلام دنیا",
            "avg_logprob": -0.01, "no_speech_prob": 0.0,
            "compression_ratio": 1.0,
            "words": [
                {"word": "سلام", "start": 0.0, "end": 0.2, "probability": 0.99},
                {"word": "دنیا", "start": 0.2, "end": 0.5, "probability": 0.98},
            ]
        }]


class ContractV2Tests(unittest.TestCase):
    def test_safe_normalization(self):
        cases = [
            ("علي كتاب ۱۲۳", "علی کتاب 123"),
            ("پورت ٨٠٨٠", "پورت 8080"),
            ("کد ۰۰۴۷", "کد 0047"),
            ("نمره 6, 5 یا 7", "نمره 6, 5 یا 7"),
            ("هشت کیک", "هشت کیک"),
            ("  کمتر  از بیس روز  ", "کمتر از بیس روز"),
            ("۱۹،۵۰۰", "19،500"),
            ("۶٫۵", "6٫5"),
            ("", ""),
        ]
        for raw, expected in cases:
            self.assertEqual(normalize(raw), expected)
            self.assertEqual(normalize(normalize(raw)), expected)

    def test_ambiguous_numeric_warning(self):
        result = validate_transcription(
            "نمره 6, 5 یا 7",
            [{"word": "6,", "probability": 0.95}]
        )
        self.assertEqual(result["validation_status"], "needs_review")
        self.assertIn("ambiguous_numeric_format", result["warnings"])

    def test_audio_preprocessing_for_quiet_speech(self):
        source = Path(__file__)
        quiet = np.concatenate((np.zeros(1600), np.full(1600, 0.025))).astype(np.float32)
        filtered = quiet.copy()
        engine = FakeEngine()
        with patch("stt_v2.decode", return_value=quiet) as decode, patch("stt_v2.highpass_pcm", return_value=filtered) as highpass, patch.object(
            engine, "recognize", wraps=engine.recognize
        ) as recognize:
            result = STTService(engine).transcribe(source, debug=True)

        decode.assert_called_once_with(source)
        highpass.assert_called_once_with(quiet, 70)
        model_audio = recognize.call_args.args[0]
        self.assertEqual(model_audio.dtype, np.float32)
        self.assertEqual(model_audio.size, quiet.size)
        self.assertGreater(float(model_audio.max()), float(quiet.max()))
        self.assertEqual(result["debug"]["preprocessing"]["highpass_hz"], 70)
        self.assertGreater(result["debug"]["preprocessing"]["gain_db"], 0)
        self.assertEqual(result["raw_text"], "سلام دنیا")

    def test_audio_preprocessing_preserves_clear_audio_and_silence(self):
        source = Path(__file__)
        quiet = np.full(3200, 0.025, dtype=np.float32)
        for samples, enabled in ((quiet * 8, True), (quiet, False)):
            engine = FakeEngine()
            with self.subTest(enabled=enabled, peak=float(samples.max())), patch(
                "stt_v2.decode", return_value=samples
            ) as decode, patch.object(engine, "recognize", wraps=engine.recognize) as recognize:
                result = STTService(engine, preprocess=enabled).transcribe(source, debug=True)
                decode.assert_called_once_with(source)
                self.assertIs(recognize.call_args.args[0], samples)
                self.assertIsNone(result["debug"]["preprocessing"]["highpass_hz"])
                self.assertEqual(result["debug"]["preprocessing"]["gain_db"], 0.0)

        self.assertEqual(speech_gain(quiet), 1.0)
        spiky = np.concatenate((np.zeros(1600), np.full(1600, 0.025))).astype(np.float32)
        spiky[-1] = 0.75
        self.assertLessEqual(speech_gain(spiky) * float(spiky.max()), 0.98)

    def test_api_lifecycle_and_transcription(self):
        service = STTService(FakeEngine())
        with TestClient(create_app(service)) as client:
            health = client.get("/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json()["status"], "ready")
            with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                f.write(b"fake audio")
                f.flush()
                with patch("stt_v2.decode", return_value=np.full(16000, 0.2, dtype=np.float32)):
                    response = client.post(
                        "/v1/transcribe",
                        files={"file": ("test.wav", b"fake audio", "audio/wav")}
                    )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["text"], "سلام دنیا")
            self.assertEqual(response.json()["status"], "ok")

    def test_empty_and_missing_file(self):
        with TestClient(create_app(STTService(FakeEngine()))) as client:
            empty = client.post("/v1/transcribe", files={"file": ("empty.wav", b"", "audio/wav")})
            missing = client.post("/v1/transcribe", files={})
            self.assertEqual(empty.status_code, 422)
            self.assertEqual(missing.status_code, 422)

    def test_llm_payload_skips_no_speech(self):
        self.assertIsNone(build_llm_payload({"status": "no_speech", "text": ""}))
        result = {
            "request_id": "test-id", "status": "ok", "language": "fa",
            "text": "سلام دنیا", "validation_status": "no_warning",
            "warnings": [], "low_confidence_words": [], "ambiguous_numbers": []
        }
        payload = build_llm_payload(result, source="audio_file")
        self.assertEqual(payload["text"], "سلام دنیا")
        self.assertEqual(payload["source"], "audio_file")

    def test_groq_whisper_engine_recognize(self):
        fake_resp = type("FakeResp", (), {
            "raise_for_status": lambda self: None,
            "json": lambda self: {
                "text": "قیمت دلار چند است",
                "words": [
                    {"word": "قیمت", "start": 0.0, "end": 0.3},
                    {"word": "دلار", "start": 0.3, "end": 0.7},
                ],
                "segments": [
                    {
                        "start": 0.0,
                        "end": 0.8,
                        "text": "قیمت دلار چند است",
                        "avg_logprob": -0.15,
                        "no_speech_prob": 0.01,
                        "compression_ratio": 1.0,
                    }
                ],
            },
        })()
        engine = GroqWhisperEngine(api_key="test-groq-key", model_id="whisper-large-v3-turbo")
        with patch("stt_v2.httpx.post", return_value=fake_resp) as mock_post:
            text, rows = engine.recognize(np.zeros(16000, dtype=np.float32))
        self.assertEqual(text, "قیمت دلار چند است")
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]["words"]), 2)
        self.assertGreater(rows[0]["words"][0]["probability"], 0.8)
        self.assertEqual(mock_post.call_args.kwargs["data"]["model"], "whisper-large-v3-turbo")


if __name__ == "__main__":
    unittest.main()
