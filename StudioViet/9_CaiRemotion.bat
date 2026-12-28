@echo off
chcp 65001 >nul
title Studio Viet - Cai trinh chinh sua Remotion
cd /d "%~dp0"
echo === Cai trinh chinh sua Remotion (xem lai va sua tung cau sau Buoc 2) ===
where node >nul 2>&1
if errorlevel 1 (
  echo [..] Cai Node.js LTS...
  winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
  set "PATH=%PATH%;C:\Program Files\nodejs"
)
pushd "%~dp0remotion_edit"
echo [..] Cai thu vien Remotion - khoang 1-2 phut...
call npm install --no-audit --no-fund
if errorlevel 1 (echo [LOI] npm install that bai. & popd & pause & exit /b 1)
echo [..] Tai trinh duyet dung hinh cho Remotion - khoang 100MB, chi 1 lan...
call npx remotion browser ensure
popd
echo.
echo XONG! Mo lai Studio Viet. Sau Buoc 2, bam "Mo trinh chinh sua Remotion" o Buoc 3.
pause
