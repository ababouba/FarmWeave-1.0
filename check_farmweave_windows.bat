@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title FarmWeave - Local Diagnostics
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1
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
goto finish

:use_py
py -3 run.py --doctor
goto finish

:use_python
python run.py --doctor

:finish
echo.
pause
endlocal
