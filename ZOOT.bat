@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" ZOOT.pyw
) else (
    start "" pythonw ZOOT.pyw
)
