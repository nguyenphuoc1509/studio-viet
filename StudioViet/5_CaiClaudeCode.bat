@echo off
chcp 65001 >nul
title Cai Claude Code (dung goi Pro trong Studio Viet)
where claude >nul 2>&1
if errorlevel 1 (
  echo [..] Cai Claude Code...
  call npm install -g @anthropic-ai/claude-code
)
where claude >nul 2>&1 || (echo [LOI] Chua cai duoc. Kiem tra Node.js roi chay lai. & pause & exit /b 1)
echo.
echo ============================================================
echo  DANG NHAP / DANG NHAP LAI CLAUDE CODE
echo  - Chon dang nhap bang tai khoan Claude (Pro), KHONG chon API.
echo  - Trinh duyet mo ra -^> bam Cho phep -^> quay lai cua so nay.
echo  Chay lai file nay moi khi Studio Viet bao "loi dang nhap".
echo ============================================================
pause
call claude auth login
if errorlevel 1 (
  echo Lenh "claude auth login" khong chay duoc, mo che do tuong tac: go /login, xong go /exit
  claude
)
echo.
echo XONG. Trong Studio Viet chon "Claude Code - Sonnet (goi Pro)".
pause
