@echo off
setlocal
cd /d "%~dp0"
if exist ".runtime\python\tools\python.exe" goto ready
echo Setting up Viralo for 64-bit Windows. The first run needs internet access.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows_bootstrap.ps1"
if errorlevel 1 goto failed
:ready
".runtime\python\tools\python.exe" windows_setup.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo Setup stopped. Check the message above, then run Start Viralo.cmd again.
pause
exit /b 1
