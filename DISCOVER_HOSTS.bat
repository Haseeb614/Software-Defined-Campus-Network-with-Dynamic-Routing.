@echo off
rem Run the discovery helper, which generates host traffic for the controller to observe.
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\discover_hosts.ps1"
if errorlevel 1 pause
