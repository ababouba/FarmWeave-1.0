@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title FarmWeave - First Account Setup Help
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1

echo.
echo  FarmWeave - First Account Setup
 echo ===============================
echo  The one-time setup token has been removed.
echo  Open the FarmWeave browser page and create your local account.
echo  The first account automatically receives SUPERVISOR access.
echo  This helper does not start a second server.
echo.
where py >nul 2>nul
if not errorlevel 1 (
  py -3 run.py --show-setup-token
  goto finish
)
where python >nul 2>nul
if not errorlevel 1 (
  python run.py --show-setup-token
  goto finish
)
echo Python 3.10 or newer was not found.
:finish
echo.
pause
endlocal
