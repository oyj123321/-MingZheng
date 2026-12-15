@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (
  set "PY=.venv\Scripts\python.exe"
) else (
  set "PY=python"
)
"%PY%" -c "import flask,PIL" >nul 2>&1
if errorlevel 1 (
  python -m venv .venv || goto fail
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
  set "PY=.venv\Scripts\python.exe"
)
"%PY%" launch.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Please check Python and dependencies. See README.md.
pause
