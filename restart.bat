@echo off
setlocal EnableExtensions
set "RC=0"
chcp 65001 >nul 2>&1
title webNovel restart
cd /d "%~dp0"

echo.
echo ========================================
echo   webNovel restart
echo ========================================
echo.

where powershell.exe >nul 2>&1
if errorlevel 1 (
    echo [ERROR] powershell.exe not found in PATH
    goto :finish
)

if not exist "%~dp0scripts\restart-all.ps1" (
    echo [ERROR] scripts\restart-all.ps1 not found
    set "RC=1"
    goto :finish
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\restart-all.ps1" %*
set "RC=%ERRORLEVEL%"

echo.
if not "%RC%"=="0" (
    echo [ERROR] restart failed, exit code %RC%
    echo Check message above. Try: powershell -File scripts\restart-all.ps1
) else (
    echo OK. Service windows should open. This window can close after a key press.
    echo   Web http://localhost:4440
    echo   API http://localhost:4441/docs
)

:finish
if not defined RC set "RC=1"
echo.
pause
endlocal & exit /b %RC%
