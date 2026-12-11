@echo off
setlocal
cd /d "%~dp0"
set "PYEXE=python"
if exist ".venv\Scripts\python.exe" set "PYEXE=.venv\Scripts\python.exe"

if "%~1"=="" (
    "%PYEXE%" arknights_hotupdate.py --interactive
    pause
) else (
    "%PYEXE%" arknights_hotupdate.py %*
)
