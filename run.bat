@echo off
cd /d "%~dp0"
echo Starting KERNEL: BREACH at http://127.0.0.1:8000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
python -c "import uvicorn; uvicorn.run('server:app', host='127.0.0.1', port=8000, reload=True)"
pause