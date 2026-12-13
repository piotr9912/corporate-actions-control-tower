@echo off
setlocal
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto ready
py -3 -m venv .venv || goto failed
:ready
set "PY=.venv\Scripts\python.exe"
if exist .venv\beacon-ready goto run
"%PY%" -m pip install -r requirements.txt || goto failed
echo ok > .venv\beacon-ready
:run
echo Po komunikacie Uvicorn running otworz http://127.0.0.1:8010
"%PY%" -m uvicorn desk.app:app --port 8010 --no-access-log || goto failed
exit /b 0
:failed
echo Sprawdz bledy powyzej i START_PL.md
pause
exit /b 1
