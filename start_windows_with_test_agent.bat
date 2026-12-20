@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set FARMW_TEST_AGENT_URL=http://127.0.0.1:8787
call start_windows.bat
endlocal
