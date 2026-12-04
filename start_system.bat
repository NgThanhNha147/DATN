@echo off
chcp 65001 >nul
set "PROJECT_ROOT=%~dp0"
set "PYTHON_EXE=%PROJECT_ROOT%.venv\Scripts\python.exe"
set "RERUN_EXE=%PROJECT_ROOT%.venv\Scripts\rerun.exe"
cd /d "%PROJECT_ROOT%"
set "PYTHONPATH=%PROJECT_ROOT%"

if not exist "%PYTHON_EXE%" (
    echo [LOI] Khong tim thay moi truong Python: %PYTHON_EXE%
    echo Hay tao .venv va cai dat requirements.txt truoc khi khoi dong.
    pause
    exit /b 1
)

echo [1/2] Khoi dong Tang Soi Ky Thuat Sau Rerun Server (Cong 9090)...
if exist "%RERUN_EXE%" (
    start "RerunDeepInspector" /min "%RERUN_EXE%" --serve-web --web-viewer-port 9090 --port 9876 --cors-allow-origin "*" --hide-welcome-screen
) else (
    echo [CANH BAO] Khong tim thay Rerun CLI; bo qua Deep Inspector.
)

echo [2/2] Khoi dong He Thong Trung Tam V-ForensicTwin (http://127.0.0.1:8080)...
start "" "http://127.0.0.1:8080"
"%PYTHON_EXE%" -m uvicorn src.api.server:app --host 127.0.0.1 --port 8080
