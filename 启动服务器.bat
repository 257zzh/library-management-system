@echo off
chcp 65001 >nul
title 图书借阅管理系统
echo.
echo ================================================
echo      正在启动图书借阅管理系统...
echo      启动后浏览器访问: http://127.0.0.1:5000
echo      按 Ctrl+C 或关闭本窗口即可停止服务器
echo ================================================
echo.
E:\PythonProject\.venv\Scripts\python.exe app.py
pause
