$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Error "Virtual environment not found at $Python. Run 'py -m venv .venv' first."
}

Write-Host "Bootstrapping BLACK MARKET AI demo database, RL policy, and Hybrid RAG index..." -ForegroundColor Cyan
& $Python (Join-Path $Root "scripts\bootstrap_demo.py")

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
$BackendJob = Start-Job -ScriptBlock {
    param($Py, $RepoRoot)
    Set-Location $RepoRoot
    $env:PREWARM_RAG_MODELS = "true"
    & $Py -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
} -ArgumentList $Python, $Root

try {
    Write-Host "Starting Vite React frontend on http://localhost:5173 ..." -ForegroundColor Green
    npm --prefix (Join-Path $Root "frontend") run dev
}
finally {
    Write-Host "Stopping FastAPI backend..." -ForegroundColor Yellow
    Stop-Job $BackendJob -ErrorAction SilentlyContinue
    Remove-Job $BackendJob -ErrorAction SilentlyContinue
}
