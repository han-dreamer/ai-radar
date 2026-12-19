@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto run
where uv >nul 2>&1
if errorlevel 1 goto usepip
uv sync --frozen --no-dev
if errorlevel 1 goto failed
goto run

:usepip
python -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed

:run
echo AI Radar - http://127.0.0.1:8765
.venv\Scripts\python.exe -m radar %*
if errorlevel 1 goto failed
exit /b 0

:failed
echo Check Python 3.11+ and network access. See README.md for setup steps.
pause
exit /b 1
