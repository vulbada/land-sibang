@echo off
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Python 3 not found in PATH. Please install Python 3.10+.
        pause
        exit /b 1
    )
    start "" /B python "%~dp0run_app.py" %* >nul 2>nul
    exit /b 0
)
start "" pythonw "%~dp0run_app.py" %* >nul 2>nul
endlocal
exit /b 0
