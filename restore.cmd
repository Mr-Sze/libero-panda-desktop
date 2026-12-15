@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\restore.ps1" %*
set RC=%errorlevel%
if not "%RC%"=="0" echo Setup failed. Check the message above and re-run to resume.
if "%~1"=="" pause
exit /b %RC%
