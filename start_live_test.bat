@echo off
cd /d "%~dp0"

REM Skip noisy huggingface metadata calls on startup (weights are already cached).
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1

echo Starting API in background...
start "Live Director API" cmd /k "set HF_HUB_OFFLINE=1&& set TRANSFORMERS_OFFLINE=1&& python run_api.py"

echo Starting dycast bridge in background...
start "Dycast Bridge" cmd /k "cd /d "%~dp0vendor\dycast" && npm run dev"

echo Waiting 15s for API + Melo + dycast to come up...
ping -n 16 127.0.0.1 >nul

echo.
echo === NEXT STEP ===
echo dycast window should show a local URL like http://localhost:5173/
echo Open it in your browser, enter the room id, and click connect.
echo (If VITE_AUTO_RELAY_ON_CONNECT=1, relay starts automatically.)
echo.

echo Launching test UI...
python run_live_test.py
set "RC=%ERRORLEVEL%"
echo.
echo Test UI exited with code %RC%.
echo (API and dycast windows are still running. Close them manually.)
pause
