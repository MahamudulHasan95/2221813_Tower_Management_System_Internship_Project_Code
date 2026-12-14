@echo off
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 -m venv .venv) || (python -m venv .venv)
if not exist .venv\Scripts\python.exe (echo Python 3.10 or newer required. & pause & exit /b 1)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 echo Django installation unavailable. The standalone local server can still run.
.venv\Scripts\python.exe -m backend.setup
pause
