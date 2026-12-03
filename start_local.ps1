param(
    [switch]$SkipTTS
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

$MainPy = Join-Path $Root ".venv\Scripts\python.exe"
$TTSPy = Join-Path $Root "TerminalTTS\.venv\Scripts\python.exe"

if (-not (Test-Path $MainPy)) {
    throw "Main .venv not found at $MainPy"
}

Write-Host "Launching TerminalSTT (:8001), TerminalLLM (:8002), Orchestrator (:8000)..."
$procs = @()

$procs += Start-Process -FilePath $MainPy -ArgumentList "-m", "uvicorn", "api_v2:app", "--host", "127.0.0.1", "--port", "8001" -WorkingDirectory (Join-Path $Root "TerminalSTT") -PassThru
$procs += Start-Process -FilePath $MainPy -ArgumentList "-m", "uvicorn", "TerminalLLM.service.app:app", "--host", "127.0.0.1", "--port", "8002" -WorkingDirectory $Root -PassThru

if (-not $SkipTTS) {
    if (Test-Path $TTSPy) {
        $procs += Start-Process -FilePath $TTSPy -ArgumentList "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8003" -WorkingDirectory (Join-Path $Root "TerminalTTS") -PassThru
    } else {
        Write-Warning "TerminalTTS\.venv not found; skipping local TTS (configure remote TTS_URL in .env)."
    }
}

$procs += Start-Process -FilePath $MainPy -ArgumentList "-m", "uvicorn", "orchestrator.app:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $Root -PassThru

Write-Host "All services started. Web UI: http://127.0.0.1:8000"
Write-Host "Press Ctrl+C or close child windows to stop. PIDs: $($procs.Id -join ', ')"
