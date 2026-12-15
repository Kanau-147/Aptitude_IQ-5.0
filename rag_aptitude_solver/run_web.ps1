<#
.SYNOPSIS
    Launch the standalone Gemini/Claude/GPT-inspired AptitudeIQ Web UI.
.DESCRIPTION
    Reuses the existing .venv (or creates one if missing), ensures .env and SQLite
    data/aptitudeiq.db are initialized without overwriting any secrets or local records,
    and launches web_app.py on http://127.0.0.1:8000.
#>

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "=====================================================================" -ForegroundColor Cyan
Write-Host " AptitudeIQ Web UI — Multi-Color AI Tutor, Practice & Mock Exam Studio" -ForegroundColor Cyan
Write-Host "=====================================================================" -ForegroundColor Cyan

# 1. Check Python version (3.10+)
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Host "[ERROR] Python is not installed or not in PATH. Please install Python 3.11+." -ForegroundColor Red
    exit 1
}

$isSupported = & python -c "import sys; print(int(sys.version_info >= (3, 10)))"
if ($isSupported -ne "1") {
    Write-Host "[ERROR] Python 3.10 or newer is required." -ForegroundColor Red
    exit 1
}

# 2. Create or reuse virtual environment
if (-not (Test-Path ".venv")) {
    Write-Host "[1/5] Creating virtual environment (.venv)..." -ForegroundColor Yellow
    & python -m venv .venv
} else {
    Write-Host "[1/5] Using existing virtual environment (.venv)."
}

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$venvPip = Join-Path $PSScriptRoot ".venv\Scripts\pip.exe"

# 3. Install requirements only if core deps are missing or SKIP_PIP_INSTALL is not set
$hasDeps = & $venvPython -c "import importlib.util; print('ok' if all(importlib.util.find_spec(m) for m in ('dotenv', 'sympy', 'groq', 'pinecone')) else 'missing')"
if ($hasDeps -ne "ok" -and -not $env:SKIP_PIP_INSTALL) {
    Write-Host "[2/5] Installing missing packages from requirements.txt..." -ForegroundColor Yellow
    & $venvPip install torch --index-url https://download.pytorch.org/whl/cpu
    & $venvPip install -r requirements.txt
} else {
    Write-Host "[2/5] Core Python dependencies already ready."
}

# 4. Ensure .env exists without overwriting user's keys
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "[3/5] Created .env from .env.example. Add your API keys to .env for live AI solving." -ForegroundColor Yellow
} else {
    Write-Host "[3/5] Preserved existing .env file."
}

# 5. Safely initialize / migrate SQLite database
Write-Host "[4/5] Verifying local SQLite database (data/aptitudeiq.db)..."
& $venvPython -c "from core.student_db import init_db; print('      SQLite ready:', init_db())"

# 6. Start the standalone Web UI server (accessible on PC and same-Wi-Fi mobile devices)
Write-Host "[5/5] Launching AptitudeIQ Web UI on port 8000 (PC + Wi-Fi mobile access)..." -ForegroundColor Green
& $venvPython web_app.py --host 0.0.0.0 --port 8000
