@echo off
setlocal
cd /d "%~dp0"
echo === VYROLA Studio — Installation Windows ===
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
if errorlevel 1 (
  echo.
  echo [ERREUR] L'installation a rencontre un probleme (code %ERRORLEVEL%).
  pause
  exit /b %ERRORLEVEL%
)
echo.
echo Installation terminee. Lancez "Vyrola Studio.bat" pour demarrer.
pause
