@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\actualizar.ps1
echo.
echo Abriendo Fava...
powershell -NoProfile -Command "if (-not (Get-NetTCPConnection -LocalPort 5000 -State Listen -ErrorAction SilentlyContinue)) { Start-Process fava -ArgumentList 'data\ledgers\llc.beancount' -WindowStyle Minimized }"
timeout /t 4 >nul
start "" http://127.0.0.1:5000
echo.
echo Revisa los chequeos de arriba. Si dicen OK, todo esta bien.
pause
