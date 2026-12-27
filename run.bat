@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
set "PYTHONUTF8=1"

if not exist "%PY%" (
  echo [UltraView] Lan dau chay: dang tao moi truong Python...
  where py >nul 2>nul && py -3 -m venv .venv
  if not exist "%PY%" python -m venv .venv
  if not exist "%PY%" (
    echo [UltraView] Khong tim thay Python 3.
    echo [UltraView] Cai Python tu https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) roi chay lai.
    pause
    exit /b 1
  )
)

fc /b requirements.txt .venv\req.txt >nul 2>nul
if errorlevel 1 (
  echo [UltraView] Dang cai thu vien...
  "%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt
  if errorlevel 1 (
    echo [UltraView] Cai thu vien that bai.
    pause
    exit /b 1
  )
  copy /y requirements.txt .venv\req.txt >nul
)

"%PY%" -m ultraview %*
if errorlevel 1 pause
