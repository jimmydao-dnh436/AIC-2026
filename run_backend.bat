@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
echo ===================================================
echo [AIC-2026] Starting Backend FastAPI on port 8000...
echo ===================================================
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pause
