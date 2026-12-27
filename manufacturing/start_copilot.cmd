@echo off
rem ERPsim Co-pilot: double-click to start. First run sets everything up (about 5 minutes).
setlocal
cd /d "%~dp0"
title ERPsim Co-pilot (Manufacturing)

if exist ".venv\Scripts\python.exe" goto venv_ok
echo Step 1 of 3: creating the project's own Python in .venv (about 30 s, nothing downloads yet) ...
py -3.12 -m venv .venv
if errorlevel 1 python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo Could not create .venv. Install Python 3.12 from python.org and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
:venv_ok

rem Install or update the add-ons whenever requirements.txt changes
fc /b "requirements.txt" ".venv\requirements.installed" >nul 2>&1
if errorlevel 1 (
  echo Step 2 of 3: downloading the add-ons from pypi.org ^(about 150 MB, 2-5 minutes^). You should see progress lines.
  echo If nothing moves for 2 minutes: the Wi-Fi blocks pypi.org ^(try a phone hotspot^) or antivirus is scanning.
  ".venv\Scripts\python.exe" -m pip install --timeout 30 --retries 3 --progress-bar on -r requirements.txt
  if errorlevel 1 (
    echo.
    echo The install failed. See docs\TROUBLESHOOTING.md, or send the red text above.
    pause
    exit /b 1
  )
  copy /y "requirements.txt" ".venv\requirements.installed" >nul
)

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Created .env. Add your Gemini key: double-click edit_settings.cmd
)
if not exist "config.yaml" copy "config.example.yaml" "config.yaml" >nul
rem Skip Streamlit's one-time "Email:" question
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" 2>nul
  > "%USERPROFILE%\.streamlit\credentials.toml" echo [general]
  >> "%USERPROFILE%\.streamlit\credentials.toml" echo email = ""
)

echo.
echo Step 3 of 3: starting the co-pilot in your browser (http://localhost:8502; the Logistics co-pilot uses 8501, so both can run) ...
echo Leave this window open while you play. Close it, or press Ctrl+C, to stop.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8502
pause
