@echo off
setlocal
cd /d "%~dp0"
title Issue Salim Automation

set "PY="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  python --version >nul 2>&1
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo Python was not found. Install Python from python.org and check Add python.exe to PATH.
  pause
  exit /b 1
)

%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo Package installation failed.
  pause
  exit /b 1
)
%PY% -m playwright install chromium
if errorlevel 1 (
  echo Chromium installation failed.
  pause
  exit /b 1
)

for /f "delims=" %%I in ('%PY% -c "import sys; print(sys.executable)"') do set "PYEXE=%%I"
set "PYW=%PYEXE:python.exe=pythonw.exe%"
if exist "%PYW%" (
  start "" "%PYW%" "%~dp0app_gui.py"
) else (
  start "" "%PYEXE%" "%~dp0app_gui.py"
)
exit /b 0
