@echo off
chcp 65001 >nul
cd /d "%~dp0"

REM ── Neu thu muc du lieu KHONG nam o "G:\My Drive\BIGDATA\data_music", bo chu REM o dong duoi va sua duong dan:
REM set DATA_DIR=D:\BIGDATA\data_music
if not defined DATA_DIR if exist "%~dp0..\..\data_music\processed\events_clean.parquet" set "DATA_DIR=%~dp0..\..\data_music"

python -c "import fastapi, uvicorn, lightgbm, gradio, pyarrow" 2>nul || python -m pip install -r ..\requirements.txt
python server.py
pause
