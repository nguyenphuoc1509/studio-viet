@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Studio Viet - Cap nhat nhan dang + dich
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "VENV=%~dp0..\VoiceAI-Local\VieNeu-TTS\.venv"
echo [..] Cai FunASR (nhan dang tieng Trung chinh xac hon)...
uv pip install --python "%VENV%" "transformers==4.57.6" funasr modelscope
set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
where ollama >nul 2>&1 && set "OLLAMA=ollama"
start "" /min "%OLLAMA%" serve
timeout /t 5 >nul
echo [..] Tai model dich qwen3:8b - khoang 5GB...
"%OLLAMA%" pull qwen3:8b
echo.
echo XONG. Dong va mo lai Studio Viet.
pause
