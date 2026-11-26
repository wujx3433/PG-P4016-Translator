#!/bin/bash
# PG-P4016 映射器 — macOS 启动
cd "$(dirname "$0")" || exit 1
clear
echo "======================================"
echo "  PG-P4016 映射器"
echo "======================================"
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "❌ 没有找到 python3"
  echo "   请先安装 Python 3：https://www.python.org/downloads/"
  echo
  read -n 1 -s -r -p "按任意键关闭……"
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "首次运行：正在创建虚拟环境……"
  python3 -m venv .venv || { echo "❌ 创建虚拟环境失败"; read -n 1 -s -r -p "按任意键关闭……"; exit 1; }
  echo "正在安装依赖（需要联网，约 10 秒）……"
  ./.venv/bin/pip install -q --upgrade pip
  if ! ./.venv/bin/pip install -q -r requirements.txt; then
    echo "❌ 依赖安装失败，请检查网络"
    read -n 1 -s -r -p "按任意键关闭……"
    exit 1
  fi
  echo "✅ 准备完成"
  echo
fi

echo "正在启动，浏览器会自动打开……"
echo "（关闭这个窗口即可停止程序）"
echo
./.venv/bin/python server.py --open

echo
read -n 1 -s -r -p "程序已退出，按任意键关闭窗口……"
