@echo off
rem Opens your settings: Gemini key, OData URL, SAP user and password, team letter.
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env" >nul
start "" notepad ".env"
