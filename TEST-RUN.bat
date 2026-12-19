@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Issue Salim Bot - Generate Test

echo ============================================
echo  Issue Salim Bot - Generate Test
echo  This only creates card images. It does NOT post to Instagram.
echo ============================================
echo.

if not exist "main.py" (
  echo [ERROR] main.py was not found.
  echo Put this file inside the insta-issue-bot folder, next to main.py.
  echo.
  pause
  exit /b 1
)

set "PY="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  python --version >nul 2>&1
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [ERROR] Python was not found.
  echo Install Python from python.org, then run this file again.
  echo During installation, check "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)

echo [1/4] Python found:
%PY% --version
echo.

if not exist ".env" (
  echo [2/4] Creating .env from .env.example...
  copy /y ".env.example" ".env" >nul
) else (
  echo [2/4] Existing .env found. It will not be overwritten.
)

powershell -NoProfile -Command "$line = Get-Content -LiteralPath '.env' | Where-Object { $_ -match '^\s*GEMINI_API_KEY\s*=\s*\S+' } | Select-Object -First 1; if ($line) { exit 0 } else { exit 1 }"
if errorlevel 1 (
  echo.
  echo GEMINI_API_KEY is empty in .env.
  echo Notepad will open. Paste your Gemini key after GEMINI_API_KEY=
  echo Example: GEMINI_API_KEY=your_key_here
  echo Save with Ctrl+S, close Notepad, then return here.
  echo.
  notepad ".env"
  echo Press any key after saving and closing Notepad.
  pause >nul
  powershell -NoProfile -Command "$line = Get-Content -LiteralPath '.env' | Where-Object { $_ -match '^\s*GEMINI_API_KEY\s*=\s*\S+' } | Select-Object -First 1; if ($line) { exit 0 } else { exit 1 }"
  if errorlevel 1 (
    echo.
    echo [ERROR] GEMINI_API_KEY is still empty. Nothing was run.
    pause
    exit /b 1
  )
)
echo Gemini key is present. The key itself is not shown.
echo.

echo [3/4] Installing required packages and Chromium...
echo This can take a few minutes the first time.
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto :failed
%PY% -m playwright install chromium
if errorlevel 1 goto :failed
echo.

echo [4/4] Creating test card images...
%PY% main.py generate
if errorlevel 1 goto :failed

echo.
echo ============================================
echo  DONE. Check the newest folder inside: out
echo  Instagram was NOT posted to.
echo ============================================
if exist "out" start "" "out"
echo.
pause
exit /b 0

:failed
echo.
echo ============================================
echo  [ERROR] The test stopped. Read the message above.
echo  Send a screenshot of this window, but do NOT show your .env or API key.
echo ============================================
echo.
pause
exit /b 1
