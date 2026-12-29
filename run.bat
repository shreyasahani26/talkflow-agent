@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Run setup.bat first. & pause & exit /b 1)
start "" /min cmd /c "timeout /t 6 >nul & start http://127.0.0.1:8000"
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
