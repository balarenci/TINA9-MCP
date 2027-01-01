@echo off
setlocal
cd /d "%~dp0"
"TINA9-MCP.exe" --inspect
if errorlevel 1 (
  echo Cannot inspect the editor. Open TINA 9 and a schematic on this desktop.
  pause
  exit /b 1
)
pause
