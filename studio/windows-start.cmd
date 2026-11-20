@echo off
setlocal
cd /d "%~dp0"
if exist ".runtime\python\tools\python.exe" goto ready
echo Setting up Viralo for 64-bit Windows. The first run needs internet access.
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; New-Item -Force -Type Directory '.runtime' | Out-Null; Invoke-WebRequest -UseBasicParsing 'https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg' -OutFile '.runtime/python.zip'; if ((Get-FileHash '.runtime/python.zip').Hash -ne '0EB85C2DFCCCCF1B17352DE4C397F69194035B7D37149EACC16F1147D93DE3B8') {throw 'Python download verification failed'}; Expand-Archive '.runtime/python.zip' '.runtime/python' -Force"
if errorlevel 1 goto failed
:ready
".runtime\python\tools\python.exe" windows_setup.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo Setup stopped. Check the message above, then run Start Viralo.cmd again.
pause
exit /b 1
