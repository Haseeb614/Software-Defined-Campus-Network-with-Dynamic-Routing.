@echo off
rem Open the guided demonstration using the scripts beside this launcher.
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run_demo.ps1"
