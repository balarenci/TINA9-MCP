@echo off
setlocal
if not exist "%~dp0TINA9-MCP.exe" (
  echo Missing TINA9-MCP.exe. Extract the complete Windows package first.
  pause
  exit /b 1
)
echo TINA9 desktop controller. Keep this console open and the test schematic visible.
echo Use one controller at a time. Submit stop to end the session.
"%~dp0TINA9-MCP.exe" --desktop --allow-control --focus-test
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" (
  echo Controller exited with code %rc%. Check the report before retrying.
  pause
)
exit /b %rc%
