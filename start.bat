@echo off
chcp 65001 >nul
title 下界要塞寻找器

echo ═══════════════════════════════════════
echo   下界要塞寻找器 — Nether Fortress Seeker
echo ═══════════════════════════════════════
echo.

:: 检查 Python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python。请安装 Python 3.8+ 后重试。
    pause
    exit /b 1
)

:: 虚拟环境
if not exist .venv\ (
    echo [1/3] 创建虚拟环境...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [错误] 创建虚拟环境失败。
        pause
        exit /b 1
    )
)

:: 激活虚拟环境并安装依赖
echo [2/3] 安装依赖...
call .venv\Scripts\activate.bat
pip install -q nbtlib numpy
if %errorlevel% neq 0 (
    echo [错误] 安装依赖失败。
    pause
    exit /b 1
)

:: 启动 GUI
echo [3/3] 启动图形界面...
echo.
python fortress_gui.py

:: 如果 GUI 关闭或出错，暂停
if %errorlevel% neq 0 (
    echo.
    echo [提示] 程序已退出 (代码 %errorlevel%)
    pause
)
