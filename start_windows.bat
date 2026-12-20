@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title FarmWeave - Local Workspace
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1

echo.
echo  FarmWeave - Local Workspace
echo ===========================
echo  Checking Python 3.10 or newer...
echo.

where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
  if not errorlevel 1 goto use_py
)

where python >nul 2>nul
if not errorlevel 1 (
  python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
  if not errorlevel 1 goto use_python
)

echo ERROR: Python 3.10 or newer was not found.
echo Install Python from https://www.python.org/downloads/windows/
echo During installation, enable the option to add Python to PATH.
echo.
pause
exit /b 1

:use_py
echo Python launcher found. Starting FarmWeave...
echo The browser will open when the local server is ready.
echo Create your local username and password in the browser on first run.
echo The first account automatically receives SUPERVISOR access; no setup token is needed.
echo You can also enter temporary simulator-only DEMO mode from the browser.
echo Keep this window open while using the application.
echo.
py -3 run.py
goto finish

:use_python
echo Python found. Starting FarmWeave...
echo The browser will open when the local server is ready.
echo Create your local username and password in the browser on first run.
echo The first account automatically receives SUPERVISOR access; no setup token is needed.
echo You can also enter temporary simulator-only DEMO mode from the browser.
echo Keep this window open while using the application.
echo.
python run.py

:finish
if errorlevel 1 (
  echo.
  echo FarmWeave stopped with an error. Read the message above.
  echo If port 8765 is already in use, close the other FarmWeave window first.
  echo.
  pause
)
endlocal
