@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title FarmWeave - Local REST Test Agent
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1
where py >nul 2>nul
if not errorlevel 1 (
  py -3 examples\external_agent_stub.py --host 127.0.0.1 --port 8787
  goto finish
)
python examples\external_agent_stub.py --host 127.0.0.1 --port 8787
:finish
if errorlevel 1 pause
endlocal
