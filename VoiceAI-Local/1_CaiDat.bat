@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title VoiceAI Local - Cai dat VieNeu-TTS

echo ============================================================
echo   CAI DAT VIENEU-TTS (clone giong tieng Viet, chay local)
echo   Toi uu cho: RTX 3070 Ti 8GB / 32GB RAM / i5-13500
echo ============================================================
echo.

REM --- 1. Kiem tra card NVIDIA ---
where nvidia-smi >nul 2>&1
if errorlevel 1 (
  echo [LOI] Khong tim thay nvidia-smi. Hay cai driver NVIDIA moi nhat tai:
  echo       https://www.nvidia.com/Download/index.aspx
  pause
  exit /b 1
)
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
echo.

REM --- 2. Kiem tra Git ---
where git >nul 2>&1
if errorlevel 1 (
  echo [..] Chua co Git, dang cai bang winget...
  winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
  set "PATH=%PATH%;C:\Program Files\Git\cmd"
)
where git >nul 2>&1
if errorlevel 1 (
  echo [LOI] Chua cai duoc Git. Tai thu cong: https://git-scm.com/download/win roi chay lai file nay.
  pause
  exit /b 1
)

REM --- 3. Cai uv (trinh quan ly Python) ---
where uv >nul 2>&1
if errorlevel 1 (
  echo [..] Dang cai uv...
  powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)
where uv >nul 2>&1
if errorlevel 1 (
  echo [LOI] Chua cai duoc uv. Dong cua so nay, mo lai va chay lai file.
  pause
  exit /b 1
)

REM --- 4. Tai ma nguon VieNeu-TTS ---
if not exist "VieNeu-TTS\.git" (
  echo [..] Dang tai VieNeu-TTS tu GitHub...
  git clone https://github.com/pnnbao97/VieNeu-TTS.git
) else (
  echo [..] Da co VieNeu-TTS, dang cap nhat...
  git -C VieNeu-TTS pull
)
if not exist "VieNeu-TTS" (
  echo [LOI] Tai ma nguon that bai. Kiem tra mang roi chay lai.
  pause
  exit /b 1
)

REM --- 5. Cai thu vien ban GPU (CUDA) ---
echo [..] Dang cai thu vien ban GPU - lan dau mat 5-15 phut, tai khoang 3-4 GB...
cd VieNeu-TTS
uv sync --extra cuda
if errorlevel 1 (
  echo [LOI] uv sync that bai. Chup man hinh loi gui lai cho Claude.
  pause
  exit /b 1
)

REM --- 6. Thu vien phu cho ban "tu nhien nhat" (can am luong chuan) ---
uv pip install --python .venv pyloudnorm

REM --- 7. Kiem tra PyTorch thay GPU ---
echo.
echo [..] Kiem tra PyTorch co dung duoc GPU khong...
uv run --no-sync python -c "import torch; print('CUDA:', torch.cuda.is_available(), '|', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'KHONG CO GPU')"
cd ..

if not exist "giong_mau" mkdir giong_mau
if not exist "van_ban" mkdir van_ban
if not exist "ket_qua" mkdir ket_qua

echo.
echo ============================================================
echo   XONG! Buoc tiep:
echo   - Bo file giong mau (.wav, 3-8 giay) vao thu muc giong_mau
echo   - Chay 2_MoGiaoDien.bat de clone thu tren giao dien web
echo   - Chay 4_ThuGiongMau.bat de so sanh cac giong mau
echo   - Chay 3_DocVanBanDai.bat de doc ca bai dai + xuat phu de
echo ============================================================
pause
