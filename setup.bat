@echo off
cd /d "%~dp0"
py -3.14 -m venv .venv || (echo Python 3.14 was not found. Install it from python.org and try again. & pause & exit /b 1)
.venv\Scripts\python -m pip install -r requirements.txt || (echo Install failed. & pause & exit /b 1)
if not exist .env copy .env.example .env
echo Setup finished. Now run run.bat
pause
