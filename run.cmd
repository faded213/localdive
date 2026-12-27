@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Create .venv and install requirements.txt first. See README.md.
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0localdive.py"
