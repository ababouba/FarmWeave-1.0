@echo off
setlocal
cd /d "%~dp0"
py -3 -m app.evaluation.mission_gate_benchmark
if errorlevel 1 (
  echo Benchmark failed. See the error above.
  exit /b 1
)
echo.
echo Reports are in the reports folder.
endlocal
