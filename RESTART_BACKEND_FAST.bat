@echo off
echo Stopping backend...
taskkill /F /IM python.exe 2>nul
timeout /t 2 /nobreak >nul

echo Starting optimized backend...
cd backend
start "Depression CRM Backend" cmd /k "python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"

echo.
echo Backend restarted with fast login optimization!
echo Login should now be much faster (under 1 second)
echo.
pause
