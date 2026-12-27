@echo off
cd /d "%~dp0backend"
start "" cmd /c "timeout /t 12 >nul & start http://localhost:8000"
.venv\Scripts\python.exe -m uvicorn site_app:app
pause
