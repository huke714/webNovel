@echo off
chcp 65001 >nul 2>&1
title webNovel 一键重启
cd /d "%~dp0"

echo.
echo ========================================
echo   AI 网文小说生成器 - 一键重启
echo ========================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\restart-all.ps1" %*
set EXITCODE=%ERRORLEVEL%

if %EXITCODE% neq 0 (
    echo.
    echo [错误] 重启脚本退出码 %EXITCODE%
    pause
    exit /b %EXITCODE%
)

echo.
echo 本窗口可关闭；服务在新建的 PowerShell 窗口中运行。
timeout /t 5 >nul
exit /b 0
