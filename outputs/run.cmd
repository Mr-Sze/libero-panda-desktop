@echo off
setlocal
cd /d "%~dp0"
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PATH=%~dp0..\work\env;%~dp0..\work\env\Library\bin;%PATH%"
echo Starting LIBERO - Franka Panda ...
"%~dp0..\work\env\python.exe" "%~dp0control.py" %*
if errorlevel 1 pause
