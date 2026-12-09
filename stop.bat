@echo off
setlocal
cd /d "%~dp0"
python -c "import json, pathlib, subprocess, urllib.request; p=pathlib.Path('data/server.pid'); info=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}; port=info.get('port', 8000); pid=info.get('pid'); (urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/api/system/shutdown', method='POST'), timeout=2) if port else None)" 2>nul
if exist "data\server.pid" (
    for /f "usebackq delims=" %%P in (`python -c "import json,pathlib; print(json.loads(pathlib.Path('data/server.pid').read_text(encoding='utf-8')).get('pid',''))" 2^>nul`) do (
        if not "%%P"=="" taskkill /F /PID %%P >nul 2>nul
    )
    del /f /q "data\server.pid" >nul 2>nul
)
endlocal
exit /b 0
