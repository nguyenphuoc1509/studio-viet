@echo off
chcp 65001 >nul
cd /d "%~dp0"
title VoiceAI Local - So sanh giong mau
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
echo Doc 1 doan thu bang TUNG giong mau trong giong_mau\
echo Ket qua: ket_qua\thu_giong\  - nghe va giu lai giong hay nhat
echo.
uv run --no-sync --project VieNeu-TTS python doc_dai.py --thu-giong
pause
