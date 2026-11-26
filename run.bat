@echo off
setlocal
title PG-P4016 映射器
cd /d "%~dp0"

echo ======================================
echo   PG-P4016 映射器
echo ======================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [X] 没有找到 Python
  echo     请先安装 Python 3: https://www.python.org/downloads/
  echo     安装时务必勾选 "Add Python to PATH"
  echo.
  pause
  exit /b 1
)

rem 把临时目录指到短路径，避免依赖构建时超出 Windows 路径长度限制
if not exist "C:\p4016tmp" mkdir "C:\p4016tmp" >nul 2>nul
set "TMP=C:\p4016tmp"
set "TEMP=C:\p4016tmp"

if not exist ".venv" (
  echo 首次运行：正在创建虚拟环境……
  python -m venv .venv
  if errorlevel 1 (
    echo [X] 创建虚拟环境失败
    pause
    exit /b 1
  )

  echo 正在安装依赖（需要联网，约 10 秒）……
  .venv\Scripts\python -m pip install -q --upgrade pip
  .venv\Scripts\python -m pip install -q pynput
  if errorlevel 1 (
    echo [X] 核心依赖安装失败，请检查网络
    pause
    exit /b 1
  )
  .venv\Scripts\python -m pip install -q vgamepad
  if errorlevel 1 (
    echo [提示] vgamepad 安装失败，XInput 模式将不可用（键盘模式不受影响）
  )
  echo [OK] 准备完成
  echo.
)

echo 正在启动，浏览器会自动打开……
echo （关闭这个窗口即可停止程序）
echo.
.venv\Scripts\python server.py --open
echo.
pause
