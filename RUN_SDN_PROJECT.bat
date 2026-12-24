@echo off
rem Start VirtualBox, the guest campus and the local browser dashboard.
setlocal
cd /d "%~dp0"
echo Starting the SDN Campus Network (dynamic policy)...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_platform.ps1" -Policy dynamic
if errorlevel 1 (
  echo.
  echo Startup failed. Check VirtualBox, the SSH key, and logs.
  pause
  exit /b 1
)
pause
