@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Studio Viet - http://127.0.0.1:7861 (dong cua so nay de tat)
set "VENV=%~dp0..\VoiceAI-Local\VieNeu-TTS\.venv"
if not exist "%VENV%\Scripts\python.exe" (echo Chay 1_CaiDat.bat truoc. & pause & exit /b 1)
echo Dang mo Studio Viet... trinh duyet se tu mo http://127.0.0.1:7861
"%VENV%\Scripts\python.exe" app.py
pause
