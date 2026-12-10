@echo off
chcp 65001 >nul
cd /d "%~dp0DailyHotApi"
title DailyHotApi - http://127.0.0.1:6688
echo Chay may chu bang hot de xem loi (neu 3_SanDeTai.bat bao loi). Dong cua so de tat.
echo Thu mo: http://127.0.0.1:6688/douyin
call npm run start
pause
