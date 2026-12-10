@echo off
chcp 65001 >nul
cd /d "%~dp0"
title San de tai hot Trung Quoc
if not exist ".venv\Scripts\python.exe" (echo Chay 1_CaiDat.bat truoc. & pause & exit /b 1)
".venv\Scripts\python.exe" san_de_tai.py %*
if "%~1"=="" pause
