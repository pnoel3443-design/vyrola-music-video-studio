@echo off
rem Vyrola Music Video Studio — Windows 11 double-click launcher.
rem 1) dependency detection + automatic diagnostics
rem 2) starts the studio through the existing Mondo launcher
rem 3) opens the studio in your default browser
cd /d "%~dp0"

set "VYROLA_PY="
if exist ".venv\Scripts\python.exe" set "VYROLA_PY=.venv\Scripts\python.exe"
if not defined VYROLA_PY (
  where py >nul 2>nul && set "VYROLA_PY=py -3"
)
if not defined VYROLA_PY (
  where python >nul 2>nul && set "VYROLA_PY=python"
)
if not defined VYROLA_PY (
  echo Python 3.11+ is required. Install it from python.org, or run install.ps1 first.
  pause
  exit /b 1
)

echo === VYROLA — automatic diagnostics ===
set "PYTHONPATH=%CD%;%PYTHONPATH%"
%VYROLA_PY% -m mmv.vyrola.diagnostics
echo.
echo === Starting Vyrola Music Video Studio ===
rem Open the browser once the local server answers (detached helper).
start "" /b powershell -NoProfile -Command "$u='http://127.0.0.1:8091'; foreach($i in 1..60){ try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 \"$u/api/version\" | Out-Null; Start-Process $u; break } catch { Start-Sleep -Seconds 1 } }"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
if errorlevel 1 pause
