<#
.SYNOPSIS
    Setup and launch script for AptitudeIQ (RAG + Adaptive Learning System).
.DESCRIPTION
    Checks Python version (3.10+ / 3.11 recommended), creates .venv, installs
    CPU-only PyTorch and requirements.txt, creates .env from .env.example if missing,
    initializes the SQLite student profile database, checks configuration readiness,
    and launches Streamlit on http://localhost:8501.
#>

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "=====================================================================" -ForegroundColor Cyan
Write-Host " AptitudeIQ — Adaptive AI Learning & RAG Aptitude Solving System" -ForegroundColor Cyan
Write-Host "=====================================================================" -ForegroundColor Cyan

# 1. Check Python version (3.11+ recommended)
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Host "[ERROR] Python is not installed or not in PATH. Please install Python 3.11+." -ForegroundColor Red
    exit 1
}

$pyVersion = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Write-Host "[1/8] Detected Python $pyVersion"
$isSupported = & python -c "import sys; print(int(sys.version_info >= (3, 10)))"
if ($isSupported -ne "1") {
    Write-Host "[ERROR] Python 3.10 or newer is required (3.11 recommended)." -ForegroundColor Red
    exit 1
}

# 2. Create virtual environment if missing
if (-not (Test-Path ".venv")) {
    Write-Host "[2/8] Creating virtual environment (.venv)..." -ForegroundColor Yellow
    & python -m venv .venv
} else {
    Write-Host "[2/8] Virtual environment (.venv) already exists."
}

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$venvPip = Join-Path $PSScriptRoot ".venv\Scripts\pip.exe"
$venvStreamlit = Join-Path $PSScriptRoot ".venv\Scripts\streamlit.exe"

# 3. Install CPU PyTorch safely (without emitting stderr under ErrorActionPreference=Stop)
if (-not $env:SKIP_PIP_INSTALL) {
    Write-Host "[3/8] Checking CPU-compatible PyTorch..." -ForegroundColor Yellow
    $hasTorch = & $venvPython -c "import importlib.util; print('ok' if importlib.util.find_spec('torch') else 'missing')"
    if ($hasTorch -ne "ok") {
        & $venvPython -m pip install --upgrade pip
        & $venvPip install torch --index-url https://download.pytorch.org/whl/cpu
    } else {
        Write-Host "      PyTorch already installed."
    }

    # 4. Install project requirements
    Write-Host "[4/8] Installing dependencies from requirements.txt..." -ForegroundColor Yellow
    & $venvPip install -r requirements.txt
} else {
    Write-Host "[3-4/8] Skipping pip install (SKIP_PIP_INSTALL set)."
}

# 5. Create .env from .env.example if missing
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "[5/8] Created .env from .env.example." -ForegroundColor Yellow
    Write-Host "      IMPORTANT: Open .env and fill in PINECONE_API_KEY, PINECONE_HOST, GROQ_API_KEY, and ADMIN_PASSWORD." -ForegroundColor Magenta
} else {
    Write-Host "[5/8] Found existing .env file."
}

# 6. Initialize local SQLite database automatically
Write-Host "[6/8] Initializing local SQLite database (data/aptitudeiq.db)..."
& $venvPython -c "from core.student_db import init_db; print('      SQLite ready:', init_db())"

# 7. Check configuration readiness
Write-Host "[7/8] Checking configuration..."
& $venvPython -c "from core.config import get_config_status; s = get_config_status(); print('      Config status:', s['summary'])"

# 8. Launch Streamlit
Write-Host "[8/8] Starting AptitudeIQ Streamlit app at http://localhost:8501 ..." -ForegroundColor Green
& $venvStreamlit run app.py --server.port 8501 --server.headless false
