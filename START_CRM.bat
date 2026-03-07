@echo off
echo ========================================
echo Depression Analysis CRM - Startup
echo ========================================
echo.

echo Checking if backend is running...
netstat -ano | findstr :8000 >nul
if %errorlevel% equ 0 (
    echo [OK] Backend is already running on port 8000
) else (
    echo [INFO] Starting backend server...
    start "CRM Backend" cmd /k "cd backend && python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
    timeout /t 3 >nul
)

echo.
echo Checking if frontend is running...
netstat -ano | findstr :3000 >nul
if %errorlevel% equ 0 (
    echo [OK] Frontend is already running on port 3000
) else (
    echo [INFO] Starting frontend server...
    echo [INFO] This may take a moment for npm install...
    start "CRM Frontend" cmd /k "cd frontend && npm install && npm start"
    timeout /t 5 >nul
)

echo.
echo ========================================
echo Starting CRM Application...
echo ========================================
echo.
echo Backend:  http://localhost:8000
echo Frontend: http://localhost:3000
echo API Docs: http://localhost:8000/docs
echo.
echo Opening launcher page...
timeout /t 2 >nul
start OPEN_CRM.html

echo.
echo ========================================
echo CRM is starting!
echo ========================================
echo.
echo Press any key to close this window...
pause >nul
