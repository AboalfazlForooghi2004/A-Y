import base64
import io
import wave

from fastapi.testclient import TestClient

from app import create_app
from config import TTSConfig
from engine import BaseTTSEngine, resolve_voice_name


class FakeTTSEngine(BaseTTSEngine):
    provider = "fake-piper"
    model_name = "fa_IR-test"
    device = "cpu"
    compute_type = "onnx"

    def synthesize_wav(self, text: str, speed: float = 1.0, voice: str | None = None) -> tuple[bytes, float]:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x01\x00" * 2205)
        return buf.getvalue(), 0.1


def test_tts_endpoints_and_bearer_auth(tmp_path):
    cfg = TTSConfig(
        host="127.0.0.1",
        port=8003,
        engine="piper",
        voice="fa_IR-test",
        models_dir=tmp_path,
        speed=1.0,
        auto_download=False,
        api_token="tts-secret-123",
        log_level="WARNING",
    )
    with TestClient(create_app(engine=FakeTTSEngine(), config=cfg)) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ready"
        assert client.get("/ready").status_code == 200

        # Missing auth -> 401
        r_noauth = client.post("/v1/synthesize", json={"request_id": "r1", "text": "سلام ۱۲۳"})
        assert r_noauth.status_code == 401

        # Wrong auth -> 403
        r_bad = client.post(
            "/v1/synthesize",
            json={"request_id": "r1", "text": "سلام ۱۲۳"},
            headers={"Authorization": "Bearer wrong"},
        )
        assert r_bad.status_code == 403

        # Binary WAV response
        r_wav = client.post(
            "/v1/synthesize",
            json={"request_id": "r1", "text": "سلام ۲۶", "response_format": "wav"},
            headers={"Authorization": "Bearer tts-secret-123", "X-Request-ID": "trace-tts-1"},
        )
        assert r_wav.status_code == 200
        assert r_wav.headers["content-type"] == "audio/wav"
        assert r_wav.headers["x-request-id"] == "trace-tts-1"
        assert r_wav.content[:4] == b"RIFF"

        # JSON Base64 response with female voice alias
        r_b64 = client.post(
            "/v1/synthesize",
            json={"request_id": "r2", "text": "فاصله 3 km است", "voice": "female", "response_format": "json_base64"},
            headers={"Authorization": "Bearer tts-secret-123"},
        )
        assert r_b64.status_code == 200
        data = r_b64.json()
        assert data["status"] == "ok"
        assert data["model_info"]["model"] == "fa_IR-mana-medium"
        assert resolve_voice_name("male", "fa_IR-gyro-medium") == "fa_IR-gyro-medium"
        assert "سه کیلومتر" in data["normalized_text"]
        assert base64.b64decode(data["audio_base64"])[:4] == b"RIFF"
