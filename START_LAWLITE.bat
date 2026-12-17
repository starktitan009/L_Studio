@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.11+ is required. Install it from python.org and enable Add to PATH.
  pause
  exit /b 1
)
if not exist ".venv" py -3 -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt
python app\main.py
if errorlevel 1 pause
