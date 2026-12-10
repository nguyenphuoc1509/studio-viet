@echo off
chcp 65001 >nul
cd /d "%~dp0"
title VoiceAI Local - Doc van ban dai
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
if not exist "VieNeu-TTS\pyproject.toml" (
  echo Chua cai dat. Hay chay 1_CaiDat.bat truoc.
  pause
  exit /b 1
)
echo Doc tat ca file .txt trong thu muc van_ban bang giong mau trong giong_mau
echo Ket qua (.wav + .srt) nam trong thu muc ket_qua
echo.
uv run --no-sync --project VieNeu-TTS python doc_dai.py %*
pause
