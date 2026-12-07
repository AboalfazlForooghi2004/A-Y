from pathlib import Path

import config


def test_model_path_before_first_download(tmp_path, monkeypatch):
    root = tmp_path / 'project'
    tts = root / 'TerminalTTS'
    tts.mkdir(parents=True)
    monkeypatch.setattr(config, '_ROOT_DIR', root)
    monkeypatch.setattr(config, '_TTS_DIR', tts)

    for value, expected in (
        ('TerminalTTS/models', tts / 'models'),
        ('models', tts / 'models'),
        ('', tts / 'models'),
        (str(tmp_path / 'external-models'), tmp_path / 'external-models'),
    ):
        monkeypatch.setenv('TTS_MODELS_DIR', value)
        assert config.TTSConfig.from_env().models_dir == expected
        assert not expected.exists()
