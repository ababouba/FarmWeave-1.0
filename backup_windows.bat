@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title FarmWeave - Database Backup
set PYTHONUTF8=1
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -m app.operations.backup create
  goto finish
)
python -m app.operations.backup create
:finish
echo.
if errorlevel 1 echo Backup failed. Read the error above.
if not errorlevel 1 echo Backup created and verified. See data\backups.
echo.
pause
endlocal
