@echo off
setlocal
cd /d "%~dp0"
set "PATH=%CD%\work\env;%CD%\work\env\Library\bin;%PATH%"
set "PYTHONHOME="
set "PYTHONPATH="
"%CD%\work\env\python.exe" -B -s -X utf8 -u tools\smoke.py %*
set RC=%errorlevel%
if "%~1"=="" pause
exit /b %RC%
