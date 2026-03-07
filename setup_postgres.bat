@echo off
echo ========================================
echo PostgreSQL Setup for Depression CRM
echo ========================================
echo.

REM Check if PostgreSQL is installed
where psql >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo PostgreSQL is not installed or not in PATH
    echo.
    echo Please install PostgreSQL from:
    echo https://www.postgresql.org/download/windows/
    echo.
    echo Or use Docker:
    echo docker run --name postgres-crm -e POSTGRES_PASSWORD=postgres -p 5432:5432 -d postgres:15
    echo.
    pause
    exit /b 1
)

echo PostgreSQL found!
echo.

REM Install psycopg2
echo Installing PostgreSQL driver...
cd backend
pip install psycopg2-binary
if %ERRORLEVEL% NEQ 0 (
    echo Failed to install psycopg2-binary
    pause
    exit /b 1
)
echo.

REM Run setup script
echo Running database setup...
python setup_postgresql.py
if %ERRORLEVEL% NEQ 0 (
    echo Setup failed!
    pause
    exit /b 1
)

echo.
echo ========================================
echo Setup Complete!
echo ========================================
echo.
echo Next steps:
echo 1. Update backend/.env with PostgreSQL URL
echo 2. Restart backend
echo 3. Test the application
echo.
pause
