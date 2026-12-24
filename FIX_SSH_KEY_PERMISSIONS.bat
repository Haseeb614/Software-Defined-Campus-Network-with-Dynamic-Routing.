@echo off
rem Run the local SSH key permission helper before connecting to the Ubuntu lab.
setlocal
cd /d "%~dp0"
set "key=configs\ssh\sdn_campus_ed25519"
if not exist "%key%" goto failed
icacls "%key%" /grant:r "%USERDOMAIN%\%USERNAME%:(R)" || goto failed
icacls "%key%" /setowner "%USERDOMAIN%\%USERNAME%" || goto failed
icacls "%key%" /remove:g "HASEEB\CodexSandboxOffline" || goto failed
ssh-keygen -y -P "" -f "%key%" >nul || goto failed
echo SSH key permissions updated for the current Windows account.
pause
exit /b 0
:failed
echo Key repair failed. Run as administrator under your Windows account.
pause
exit /b 1
