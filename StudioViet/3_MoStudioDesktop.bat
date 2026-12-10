@echo off
chcp 65001 >nul
cd /d "%~dp0desktop"
title Studio Viet Desktop
where node >nul 2>&1
if errorlevel 1 (
  echo [..] Cai Node.js LTS...
  winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
  set "PATH=%PATH%;C:\Program Files\nodejs"
)
if not exist "node_modules\electron" (
  echo [..] Lan dau: tai Electron - khoang 100MB...
  call npm install
  if errorlevel 1 (echo [LOI] npm install that bai. & pause & exit /b 1)
)
start "" /b cmd /c "npx electron ."
exit
