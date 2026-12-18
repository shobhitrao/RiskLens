# RiskLens One-Command Local Launcher (Windows PowerShell)
# Usage: .\start.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$UvicornExe = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"
$ViteCmd = Join-Path $FrontendDir "node_modules\.bin\vite.cmd"

if (-not (Test-Path $UvicornExe)) {
    Write-Error "Backend venv not found at $UvicornExe. See README.md for setup."
}

Write-Host "Starting RiskLens Backend (http://127.0.0.1:8000 | Docs: /docs)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$BackendDir'; & '$UvicornExe' app.main:app --reload --host 127.0.0.1 --port 8000"

Write-Host "Starting RiskLens Frontend (http://127.0.0.1:5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$FrontendDir'; & '$ViteCmd' --host 127.0.0.1 --port 5173"

Write-Host "Done! Open http://127.0.0.1:5173 in your browser." -ForegroundColor Green
