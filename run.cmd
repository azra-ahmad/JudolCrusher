@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Missing environment. Create .venv with Python 3.11 and install requirements.txt first.
  exit /b 1
)
".venv\Scripts\python.exe" app.py
