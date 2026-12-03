import io
import wave
import unittest
from unittest.mock import patch, Mock

from fastapi.testclient import TestClient
from api import create_app
from stt import STTService, normalize, scoring_key
from llm_client import send_to_llm


class FakeEngine:
    model_id = "test-fake"
    device = "cpu"
    compute_type = "test"
    def recognize(self, audio):
        return "سلام دنيا", [{"start": 0.0, "end": 0.25, "text": "سلام دنيا"}]


def wav_bytes():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0" * 8000)
    return buffer.getvalue()


class ContractTests(unittest.TestCase):
    def test_api(self):
        with TestClient(create_app(STTService(FakeEngine()))) as c:
            self.assertEqual(c.get("/health").json()["status"], "ready")
            r = c.post("/v1/transcribe", files={"file": ("test.wav", wav_bytes(), "audio/wav")})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["text"], "سلام دنیا")
            self.assertEqual(r.json()["audio_seconds"], .25)
            self.assertIn("rtf", r.json()["timing"])
            self.assertEqual(c.post("/v1/transcribe", files={"file": ("bad", b"bad")}).status_code, 422)

    def test_normalization(self):
        self.assertEqual(normalize(" دو سه روز "), "دو سه روز")
        self.assertEqual(scoring_key("سلام، ۲۸!"), "سلام 28")

    @patch("llm_client.requests.post")
    def test_llm(self, post):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "پاسخ آزمایشی"}}]}
        post.return_value = response
        self.assertEqual(send_to_llm({"status": "ok", "text": "سلام"}, "http://example.test/v1/chat/completions", "test"), "پاسخ آزمایشی")
        self.assertEqual(post.call_args.kwargs["json"]["messages"][0]["content"], "سلام")
        with self.assertRaises(ValueError):
            send_to_llm({"status": "no_speech", "text": ""}, "http://example.test", "test")

if __name__ == "__main__":
    unittest.main()
