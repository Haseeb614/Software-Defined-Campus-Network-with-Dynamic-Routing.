@echo off
rem Stop the guest lab through the Windows control script.
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_platform.ps1"
pause
