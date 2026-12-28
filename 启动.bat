@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 五线谱转简谱（本地应用）
python app.py
if errorlevel 1 (
  echo.
  echo 启动失败，请确认已安装 Python 并加入 PATH。
  pause
)
