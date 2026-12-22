@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo See README.md for installation instructions.
  exit /b 1
)
".venv\Scripts\python.exe" -m src.kokpit_server
