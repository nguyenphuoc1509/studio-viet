@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Tai model nhan dang tieng Trung (Paraformer) - co the mat 1-3 gio neu mang cham
set "VENV=%~dp0..\VoiceAI-Local\VieNeu-TTS\.venv"
echo Tai model Paraformer-zh + VAD + dau cau + nguoi noi (~1.2GB) tu ModelScope.
echo Mang cham co the mat 1-3 gio. Cu de cua so nay chay, van dung Studio Viet binh thuong
echo (trong luc cho, Studio Viet tu dung Whisper). Neu bi ngat, chay lai file nay.
echo.
"%VENV%\Scripts\python.exe" funasr_chay.py --chi-tai
echo.
pause
