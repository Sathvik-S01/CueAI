param([ValidateRange(1, 65535)][int]$Port = 8000)

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path '.\.venv\Scripts\python.exe') -or -not (Test-Path '.\frontend\dist\index.html')) {
        throw 'Setup is incomplete. Follow the build instructions in README.md first.'
    }
    Write-Host "CueAI: http://127.0.0.1:$Port (Ctrl+C to stop)"
    & '.\.venv\Scripts\python.exe' -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) { throw "CueAI exited with code $LASTEXITCODE." }
} finally {
    Pop-Location
}
