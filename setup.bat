@echo off
title AGENT GUARD — Quick Setup
cd /d "%~dp0"

echo ============================================
echo AGENT GUARD — Flagsmith Toggle Wars
echo Track 02: AI Agents and Feature Flags
echo ============================================
echo.

:: Step 1: Copy env file
if not exist .env (
    echo [1/5] Creating .env from .env.example...
    copy .env.example .env
    echo .env created. Please edit it with your keys.
) else (
    echo [1/5] .env already exists.
)

:: Step 2: Install Python deps
echo.
echo [2/5] Installing Python dependencies...
pip install -r requirements.txt 2>&1 | find "Installing" && echo "Done." || echo "Complete."

:: Step 3: Verify Flagsmith is running
echo.
echo [3/5] Checking Flagsmith...
if curl -s http://localhost:8000/flags/ >nul 2>&1; then
    echo ✅ Flagsmith running at http://localhost:8000
else
    echo ⚠️  Flagsmith not reachable at localhost:8000
    echo   Start it: docker run -d --name flagsmith --link flagsmith-postgres:postgres \
        -p 8000:8000 flagsmith/flagsmith-mcp:latest
fi

:: Step 4: Run setup_flagsmith
echo.
echo [4/5] configuring Flagsmith flags...
python setup_flagssmith.py

:: Step 5: Generate demo data
echo.
echo [5/5] Generating demo experiment data...
python demo_prep.py

echo.
echo ============================================
echo ✅ Setup complete!
echo.
echo Next:
echo 1. Edit .env with your Evolution API + OpenRouter keys (optional for video demo)
echo 2. Watch DEMO.md for the 2-3 minute demo walkthrough
echo.
pause