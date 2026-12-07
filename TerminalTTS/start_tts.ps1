$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating isolated TerminalTTS .venv..."
    python -m venv .venv
    & ".venv\Scripts\python.exe" -m pip install --upgrade pip
    & ".venv\Scripts\python.exe" -m pip install -r requirements.txt
}

$bindHost = if ($env:TTS_HOST) { $env:TTS_HOST } else { "127.0.0.1" }
$bindPort = if ($env:TTS_PORT) { $env:TTS_PORT } else { "8003" }

Write-Host "Starting standalone TerminalTTS on ${bindHost}:${bindPort}..."
& ".venv\Scripts\python.exe" -m uvicorn app:app --host $bindHost --port $bindPort
