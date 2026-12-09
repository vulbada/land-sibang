@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
python "%~dp0run_app.py" %*
if errorlevel 1 pause
endlocal
