@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Studio Viet - Sua loi tach loi goc (Demucs)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "VENV=%~dp0..\VoiceAI-Local\VieNeu-TTS\.venv"
echo [..] Cai thu vien sphn con thieu cho Demucs...
uv pip install --python "%VENV%" sphn
"%VENV%\Scripts\python.exe" -c "import demucs.api; print('Demucs OK')"
echo.
echo XONG. Dong va mo lai Studio Viet.
pause
