@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_studio.ps1" %*
set "StudioExit=%errorlevel%"
if not "%StudioExit%"=="0" pause
exit /b %StudioExit%
