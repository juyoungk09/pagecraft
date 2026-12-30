@echo off
chcp 65001 >nul
cd /d "%~dp0"
title PageCraft

if not exist ".venv\Scripts\python.exe" (
  echo [PageCraft] 처음 실행 준비 중입니다. 몇 분 걸릴 수 있어요...
  python -m venv .venv || (echo Python이 설치되어 있지 않습니다. python.org에서 설치해 주세요. & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt

echo.
echo [PageCraft] 브라우저에서 http://127.0.0.1:8760 이 열립니다.
echo [PageCraft] 사용하는 동안 이 창을 닫지 마세요.
echo.
start "" http://127.0.0.1:8760
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8760
pause
