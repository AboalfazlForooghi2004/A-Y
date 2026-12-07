import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

from stt_v2 import STTService, configured_service, decode, highpass_pcm
from test_contract_v2 import FakeEngine


class PerformanceTests(unittest.TestCase):
    def test_exact_silence_skips_model(self):
        engine = FakeEngine()
        with patch('stt_v2.decode', return_value=np.zeros(16000, dtype=np.float32)), patch.object(engine, 'recognize') as recognize:
            result = STTService(engine).transcribe(__file__, debug=True)
        recognize.assert_not_called()
        self.assertEqual(result['status'], 'no_speech')
        self.assertEqual(result['validation_status'], 'no_transcript')
        self.assertEqual(result['timing']['asr_seconds'], 0)
        self.assertTrue(result['debug']['asr']['silence_skipped'])

    def test_faint_nonzero_audio_is_not_skipped(self):
        engine = FakeEngine()
        with patch('stt_v2.decode', return_value=np.full(1600, 0.00001, dtype=np.float32)), patch.object(engine, 'recognize', wraps=engine.recognize) as recognize:
            result = STTService(engine).transcribe(__file__)
        recognize.assert_called_once()
        self.assertEqual(result['status'], 'ok')

    def test_configured_threshold_and_decoder_options(self):
        with patch.dict(os.environ, {'STT_ENGINE':'faster-whisper', 'STT_CONFIDENCE_THRESHOLD':'0.995', 'STT_BEAM_SIZE':'3', 'STT_VAD_THRESHOLD':'0.4', 'STT_DEVICE':'cpu'}), patch('stt_v2.WhisperEngine', return_value=FakeEngine()) as factory:
            service = configured_service()
        self.assertEqual(factory.call_args.kwargs['beam_size'], 3)
        self.assertEqual(factory.call_args.kwargs['vad_threshold'], 0.4)
        with patch('stt_v2.decode', return_value=np.full(1600, 0.2, dtype=np.float32)):
            result = service.transcribe(__file__, debug=True)
        self.assertEqual(result['validation_status'], 'needs_review')
        self.assertEqual(result['debug']['validation']['confidence_threshold'], 0.995)

    def test_invalid_engine_and_threshold(self):
        with patch.dict(os.environ, {'STT_ENGINE':'unknown', 'STT_CONFIDENCE_THRESHOLD':'0.75'}):
            with self.assertRaises(ValueError):
                configured_service()
        with self.assertRaises(ValueError):
            STTService(FakeEngine(), confidence_threshold=float('nan'))

    def test_highpass_matches_ffmpeg_on_real_pcm(self):
        t = np.arange(16000) / 16000
        pcm = (0.02 * np.sin(2*np.pi*20*t) + 0.03 * np.sin(2*np.pi*400*t))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'signal.wav'
            with wave.open(str(path), 'wb') as wav:
                wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                wav.writeframes((pcm * 32767).astype('<i2').tobytes())
            actual = highpass_pcm(decode(path))
            expected = decode(path, highpass_hz=70)
        self.assertEqual(actual.dtype, np.float32)
        np.testing.assert_allclose(actual, expected, atol=2e-5, rtol=1e-4)
        self.assertLess(float(np.sqrt(np.mean(actual**2))), float(np.sqrt(np.mean(pcm**2))))
