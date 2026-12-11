@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Studio Viet - Cai doc phu de cung (RapidOCR chay bang card do hoa)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "VENV=%~dp0..\VoiceAI-Local\VieNeu-TTS\.venv"
echo [..] Cai RapidOCR...
uv pip install --python "%VENV%" --no-deps rapidocr_onnxruntime
uv pip install --python "%VENV%" pyclipper shapely six opencv-python-headless pyyaml pillow
echo [..] Chuyen onnxruntime sang ban chay card do hoa (onnxruntime-gpu)...
uv pip uninstall --python "%VENV%" onnxruntime
uv pip install --python "%VENV%" onnxruntime-gpu
"%VENV%\Scripts\python.exe" -c "import torch, onnxruntime as o; print('CUDA cho OCR:', 'CUDAExecutionProvider' in o.get_available_providers())"
"%VENV%\Scripts\python.exe" -c "from rapidocr_onnxruntime import RapidOCR; RapidOCR(); print('RapidOCR OK')"
echo.
echo XONG. Dong va mo lai Studio Viet. (Neu dong "CUDA cho OCR" la False, OCR van chay bang CPU)
pause
