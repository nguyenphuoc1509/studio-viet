@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Studio Viet - Cai dat
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "VENV=%~dp0..\VoiceAI-Local\VieNeu-TTS\.venv"
echo ============================================================
echo   CAI DAT STUDIO VIET (thuyet minh + vietsub + san de tai)
echo ============================================================
if not exist "%VENV%\Scripts\python.exe" (
  echo [LOI] Chua cai VoiceAI-Local. Chay Documents\VoiceAI-Local\1_CaiDat.bat truoc.
  pause & exit /b 1
)

REM --- ffmpeg ---
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo [..] Cai ffmpeg...
  winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
)

REM --- Ollama + model dich ---
set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
where ollama >nul 2>&1 && set "OLLAMA=ollama"
if not exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
  where ollama >nul 2>&1 || (
    echo [..] Cai Ollama - chay model dich offline...
    winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements
  )
)
start "" /min "%OLLAMA%" serve
timeout /t 6 >nul
echo [..] Tai model dich qwen3:8b - khoang 5GB - va qwen3:4b du phong...
"%OLLAMA%" pull qwen3:8b
"%OLLAMA%" pull qwen3:4b

REM --- Thu vien Python (dung chung moi truong voi VieNeu) ---
echo [..] Cai thu vien giao dien + xu ly...
uv pip install --python "%VENV%" "transformers==4.57.6" gradio pandas openpyxl soundfile requests pyyaml tqdm einops julius lameenc dora-search sentencepiece sacremoses funasr modelscope
uv pip install --python "%VENV%" --no-deps demucs openunmix
uv pip install --python "%VENV%" sphn
if errorlevel 1 (echo [LOI] Cai thu vien that bai. & pause & exit /b 1)
uv pip install --python "%VENV%" --no-deps rapidocr_onnxruntime
uv pip install --python "%VENV%" pyclipper shapely six opencv-python-headless
"%VENV%\Scripts\python.exe" -c "import onnxruntime" 2>nul || uv pip install --python "%VENV%" onnxruntime

if not exist "%~dp0..\SanDeTai-TQ\.venv" (
  echo.
  echo [!] Chua cai SanDeTai-TQ: tab "San de tai" se chua dung duoc.
  echo     Chay Documents\SanDeTai-TQ\1_CaiDat.bat neu muon dung.
)
echo.
REM --- Ung dung desktop (Electron) ---
where node >nul 2>&1
if errorlevel 1 (
  winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
  set "PATH=%PATH%;C:\Program Files\nodejs"
)
pushd "%~dp0desktop"
call npm install
popd
REM --- Trinh chinh sua Remotion (Buoc 3) ---
pushd "%~dp0remotion_edit"
call npm install --no-audit --no-fund
call npx remotion browser ensure
popd

echo XONG! Mo ung dung: 3_MoStudioDesktop.bat  (hoac ban web: 2_MoStudio.bat)
pause
