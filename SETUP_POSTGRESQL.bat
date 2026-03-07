@echo off
echo ========================================
echo PostgreSQL Database Setup
echo ========================================
echo.

echo Step 1: Checking PostgreSQL installation...
psql --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: PostgreSQL is not installed or not in PATH
    echo.
    echo Please install PostgreSQL first:
    echo 1. Run INSTALL_POSTGRESQL.bat
    echo 2. Or install manually from: https://www.postgresql.org/download/windows/
    echo.
    pause
    exit /b 1
)
echo PostgreSQL is installed!
echo.

echo Step 2: Installing Python PostgreSQL driver...
cd backend
pip install psycopg2-binary
if %errorlevel% neq 0 (
    echo ERROR: Failed to install psycopg2-binary
    echo Trying alternative...
    pip install psycopg2
    if %errorlevel% neq 0 (
        echo ERROR: Failed to install PostgreSQL driver
        pause
        exit /b 1
    )
)
echo PostgreSQL driver installed!
echo.

echo Step 3: Configuring backend...
if exist .env (
    echo Backing up existing .env to .env.backup
    copy .env .env.backup >nul
)
copy .env.postgresql .env >nul
echo Configuration updated!
echo.

echo Step 4: Creating database and tables...
python setup_postgresql.py
if %errorlevel% neq 0 (
    echo ERROR: Database setup failed
    echo.
    echo Troubleshooting:
    echo 1. Make sure PostgreSQL service is running
    echo 2. Check password in .env file
    echo 3. Try connecting manually: psql -U postgres
    echo.
    pause
    exit /b 1
)
echo.

echo ========================================
echo SETUP COMPLETE!
echo ========================================
echo.
echo Next steps:
echo 1. Restart the backend server
echo 2. Test with: python ..\quick_test.py
echo 3. Login to frontend: testuser@example.com / TestPass123!
echo.
echo Your database is now using PostgreSQL!
echo No more corruption issues!
echo.
pause
