@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Kirifune-an render worker
py -3.13 -c "import sys" >nul 2>nul
if errorlevel 1 (
  echo 這台電腦沒有 Python 3.13（Blender 的 bpy 套件需要這一版）。
  echo 按任意鍵用 winget 安裝 Python 3.13，或直接關掉視窗取消。
  pause >nul
  winget install -e --id Python.Python.3.13
  echo 安裝完成後請再按兩下這個檔案一次。
  pause
  exit /b
)
py -3.13 tools\render_worker.py
pause
