from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_compose(name):
    return yaml.safe_load((ROOT / name).read_text(encoding='utf-8'))['services']


def test_local_ports_and_planner_configuration():
    for name in ('docker-compose.local.yml', 'docker-compose.remote-tts.yml'):
        services = load_compose(name)
        for service in services.values():
            assert all(port.startswith('127.0.0.1:') for port in service.get('ports', []))
        for key in ('GEMINI_API_KEY', 'GEMINI_API_KEYS', 'GEMINI_FALLBACK_API_KEY', 'GEMINI_MODEL'):
            assert services['orchestrator']['environment'][key] == services['llm']['environment'][key]


def test_remote_tts_fallback_uses_container_dns():
    services = load_compose('docker-compose.remote-tts.yml')
    assert services['orchestrator']['environment']['TTS_FALLBACK_URL'] == '${TTS_DOCKER_FALLBACK_URL:-http://tts-fallback:8003}'
    assert 'fallback' in services['tts-fallback']['profiles']
    standalone = load_compose('TerminalTTS/docker-compose.yml')
    assert standalone['tts']['ports'] == ['${TTS_BIND_ADDRESS:-127.0.0.1}:${TTS_PORT:-8003}:8003']


def test_docker_build_excludes_credentials():
    for filename in ('.dockerignore', 'TerminalTTS/.dockerignore'):
        rules = (ROOT / filename).read_text(encoding='utf-8').splitlines()
        assert {'.env', '.env.*', '**/.env', '**/.env.*', '**/*.db', '**/models'}.issubset(rules)
