@echo off
rem Checks the Gemini key and finds a model that answers. Run start_copilot.cmd once first.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run start_copilot.cmd once first, so the add-ons are installed.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m copilot.cli --test-ai
echo.
pause
