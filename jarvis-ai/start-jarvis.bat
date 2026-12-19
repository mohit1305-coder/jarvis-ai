@echo off
title JARVIS AI Launcher
echo ============================================
echo   Starting JARVIS AI Command Center
echo ============================================

cd /d "%~dp0"

echo [1/3] Starting FastAPI backend on http://127.0.0.1:8000 ...
start "JARVIS Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

echo [2/3] Starting Next.js frontend on http://localhost:3000 ...
start "JARVIS Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo [3/3] Opening Chrome after short warm-up...
timeout /t 5 /nobreak >nul
start "" "http://localhost:3000"

echo.
echo JARVIS AI launched!
echo   Web Dashboard: http://localhost:3000
echo   Backend API:   http://127.0.0.1:8000/docs
echo.
echo Optional Windows Desktop App:
echo   cd desktop ^&^& npm install ^&^& npm start
pause
