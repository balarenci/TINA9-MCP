@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0TINA9-MCP.exe" (
  "%~dp0TINA9-MCP.exe" --self-test
) else (
  python -B server.py --self-test
)
set "result=%errorlevel%"
if "%result%"=="0" (echo PASS) else (echo FAILED)
pause
exit /b %result%
