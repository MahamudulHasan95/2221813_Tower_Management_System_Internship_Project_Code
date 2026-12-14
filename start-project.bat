@echo off
cd /d "%~dp0"
set "PY=python"
where py >nul 2>&1 && set "PY=py -3"
if exist .venv\Scripts\python.exe set "PY=.venv\Scripts\python.exe"
echo Starting TOMS V6.2 local server.
if not exist db.sqlite3 (echo Run setup-project.bat or python -m backend.setup first. & pause & exit /b 1)
echo Customer portal: http://localhost:8000/customer/login/
echo Equipment control: http://localhost:8000/controller/
%PY% -m backend.standalone %*
pause
