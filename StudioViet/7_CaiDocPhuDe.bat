@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Studio Viet - Cai doc phu de cung (RapidOCR)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "VENV=%~dp0..\VoiceAI-Local\VieNeu-TTS\.venv"
echo [..] Cai RapidOCR (doc chu Trung tren hinh)...
uv pip install --python "%VENV%" --no-deps rapidocr_onnxruntime
uv pip install --python "%VENV%" pyclipper shapely six opencv-python-headless pyyaml pillow
"%VENV%\Scripts\python.exe" -c "import onnxruntime" 2>nul || uv pip install --python "%VENV%" onnxruntime
"%VENV%\Scripts\python.exe" -c "from rapidocr_onnxruntime import RapidOCR; RapidOCR(); print('RapidOCR OK')"
echo.
echo XONG. Dong va mo lai Studio Viet.
pause
