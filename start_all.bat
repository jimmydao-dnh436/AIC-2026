@echo off
chcp 65001 >nul
echo ===================================================
echo [AIC-2026] Khoi dong toan bo he thong Web...
echo ===================================================

echo [1/3] Kiem tra va bat Qdrant & MongoDB Local Databases...
docker compose up -d qdrant mongodb

echo [2/3] Bat Backend FastAPI (Port 8000)...
start "AIC-2026 Backend (Port 8000)" cmd /k "chcp 65001 >nul & set PYTHONUTF8=1 & python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

echo [3/3] Bat Frontend React (Port 3000)...
start "AIC-2026 Frontend (Port 3000)" cmd /k "cd frontend & npm run dev"

echo.
echo ===================================================
echo [OK] Tat ca cac service da duoc khoi chay!
echo - Web UI:  http://localhost:3000
echo - Backend: http://localhost:8000/docs
echo - Qdrant:  http://localhost:6333/dashboard
echo ===================================================
pause
