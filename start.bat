@echo off
setlocal EnableExtensions
chcp 65001 >nul

REM Live Director one-click launcher.
REM Starts FastAPI + dycast Vite dev server, then opens the pywebview UI.

cd /d "%~dp0"

set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "LD_LOG=run_app.log"
set "LD_ERR=run_app.err"

echo.
echo [Live Director] Starting from:
echo %CD%
echo.

call :find_python
if errorlevel 1 goto :fail

call :check_node
if errorlevel 1 goto :fail

if not exist "vendor\dycast\node_modules" (
  echo [Live Director] vendor\dycast\node_modules not found.
  echo [Live Director] Installing dycast dependencies...
  pushd "vendor\dycast" || goto :fail
  call npm install
  if errorlevel 1 (
    popd
    echo [Live Director] npm install failed.
    goto :fail
  )
  popd
)

echo [Live Director] Python: %LD_PYTHON%
echo [Live Director] Logs: %LD_LOG% / %LD_ERR%
echo [Live Director] Launching app...
echo.

> "%LD_LOG%" echo [Live Director] log started %DATE% %TIME%
> "%LD_ERR%" echo [Live Director] err started %DATE% %TIME%
%LD_PYTHON% run_app.py 1>>"%LD_LOG%" 2>>"%LD_ERR%"
set "LD_EXIT=%ERRORLEVEL%"

echo.
echo [Live Director] App exited with code %LD_EXIT%.
if not "%LD_EXIT%"=="0" (
  echo [Live Director] Startup failed. Last error lines:
  powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Test-Path '%LD_ERR%') { Get-Content '%LD_ERR%' -Tail 40 }"
  echo.
  pause
)
exit /b %LD_EXIT%

:find_python
set "LD_PYTHON="
where py >nul 2>nul
if not errorlevel 1 (
  py -3.11 -c "import sys" >nul 2>nul
  if not errorlevel 1 set "LD_PYTHON=py -3.11"
)
if not defined LD_PYTHON (
  where python >nul 2>nul
  if not errorlevel 1 set "LD_PYTHON=python"
)
if not defined LD_PYTHON (
  echo [Live Director] Python not found. Install Python 3.11 or add it to PATH.
  exit /b 1
)
%LD_PYTHON% -c "import webview, fastapi, uvicorn" >nul 2>nul
if errorlevel 1 (
  echo [Live Director] Missing Python dependencies.
  echo [Live Director] Try: %LD_PYTHON% -m pip install -r requirements.txt
  exit /b 1
)
exit /b 0

:check_node
where node >nul 2>nul
if errorlevel 1 (
  echo [Live Director] Node.js not found. Install Node.js, then rerun start.bat.
  exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
  echo [Live Director] npm not found. Install Node.js with npm, then rerun start.bat.
  exit /b 1
)
exit /b 0

:fail
echo.
echo [Live Director] Start failed.
pause
exit /b 1
