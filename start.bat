@echo off
chcp 65001 >nul
title ProcScope - Linux /proc 内核透视面板
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ProcScope] 未检测到虚拟环境 .venv，正在自动创建...
    where py >nul 2>nul
    if %errorlevel%==0 (
        py -3.13 -m venv .venv || py -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 (
        echo [错误] 创建虚拟环境失败，请确认已安装 Python 3。
        pause
        exit /b 1
    )
    echo [ProcScope] 正在安装依赖包...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败，请检查网络连接。
        pause
        exit /b 1
    )
)

echo.
echo ===============================================
echo   ProcScope 正在启动...
echo   访问地址: http://127.0.0.1:8080
echo   停止服务: 按 Ctrl + C 或直接关闭此窗口
echo ===============================================
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8080"
".venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8080

echo.
echo [ProcScope] 服务已停止。
pause
