@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title San de tai TQ - Cai dat
echo ============================================================
echo   CAI DAT CONG CU SAN DE TAI HOT TRUNG QUOC
echo ============================================================

REM --- Node.js 20+ ---
where node >nul 2>&1
if errorlevel 1 (
  echo [..] Cai Node.js LTS...
  winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
  set "PATH=%PATH%;C:\Program Files\nodejs"
)
where node >nul 2>&1 || (echo [LOI] Chua co Node.js. Tai tai https://nodejs.org roi chay lai. & pause & exit /b 1)
node -v

REM --- Git ---
where git >nul 2>&1
if errorlevel 1 (
  winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
  set "PATH=%PATH%;C:\Program Files\Git\cmd"
)

REM --- uv ---
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>&1
if errorlevel 1 powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"

REM --- DailyHotApi (MIT) ---
if not exist "DailyHotApi\.git" (
  git clone https://github.com/imsyy/DailyHotApi.git
) else (
  git -C DailyHotApi pull
)
cd DailyHotApi
if not exist ".env" copy .env.example .env >nul
powershell -c "(Get-Content .env) -replace '^USE_LOG_FILE.*','USE_LOG_FILE = false' -replace '^CACHE_TTL.*','CACHE_TTL = 900' | Set-Content .env"
call npm install
call npm run build || (echo [LOI] Build DailyHotApi that bai. & pause & exit /b 1)
cd ..

REM --- Python + model dich ---
if not exist ".venv" uv venv .venv --python 3.11
uv pip install --python .venv torch --index-url https://download.pytorch.org/whl/cpu
uv pip install --python .venv requests openpyxl "transformers<5" sentencepiece sacremoses
if errorlevel 1 (echo [LOI] Cai thu vien Python that bai. & pause & exit /b 1)

echo.
echo XONG! Chay 3_SanDeTai.bat de quet de tai.
pause
