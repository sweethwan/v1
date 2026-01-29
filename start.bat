@echo off
echo Starting Funding Rate Arbitrage Dashboard...

:: Start Backend
start "Backend API" cmd /c "cd /d %~dp0backend && ..\venv\Scripts\python.exe main.py"

:: Start Frontend
start "Frontend UI" cmd /c "cd /d %~dp0frontend && npm run dev"

echo Services are starting in separate windows.
echo API: http://localhost:8001
echo UI: http://localhost:5173

:: Open browser automatically
timeout /t 5
start http://localhost:5173

pause
