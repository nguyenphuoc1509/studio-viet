@echo off
chcp 65001 >nul
cd /d "%~dp0VieNeu-TTS"
title VoiceAI Local - Giao dien VieNeu-TTS
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
if not exist "pyproject.toml" (
  echo Chua cai dat. Hay chay 1_CaiDat.bat truoc.
  pause
  exit /b 1
)
echo Dang khoi dong giao dien... Lan dau se tai model (~vai tram MB).
echo Trinh duyet se mo http://127.0.0.1:7860 - dong cua so nay de tat.
start "" cmd /c "timeout /t 25 >nul & start http://127.0.0.1:7860"
uv run --no-sync vieneu-web
pause
