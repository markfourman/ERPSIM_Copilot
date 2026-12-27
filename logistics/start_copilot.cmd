@echo off
rem ERPsim Co-pilot: double-click to start. First run sets everything up (about 5 minutes).
setlocal
cd /d "%~dp0"
title ERPsim Co-pilot

if exist ".venv\Scripts\python.exe" goto venv_ok
echo First run: creating the project's own Python in .venv ...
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
  echo Installing add-ons, please wait ...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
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
echo Starting the co-pilot in your browser (http://localhost:8501) ...
echo Leave this window open while you play. Close it, or press Ctrl+C, to stop.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
