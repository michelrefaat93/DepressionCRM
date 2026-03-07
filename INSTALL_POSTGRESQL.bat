@echo off
echo ========================================
echo PostgreSQL Installation Helper
echo ========================================
echo.

echo Checking if PostgreSQL installer exists...
if exist "C:\Users\miche\AppData\Local\Temp\postgresql-installer.exe" (
    echo Found installer at: C:\Users\miche\AppData\Local\Temp\postgresql-installer.exe
    echo.
    echo IMPORTANT: You need to run the installer as Administrator!
    echo.
    echo Steps:
    echo 1. Navigate to: C:\Users\miche\AppData\Local\Temp\
    echo 2. Right-click on: postgresql-installer.exe
    echo 3. Select: "Run as administrator"
    echo 4. Follow the wizard (use password: postgres)
    echo.
    echo Opening the folder now...
    explorer "C:\Users\miche\AppData\Local\Temp\"
    echo.
    echo After installation, run: SETUP_POSTGRESQL.bat
) else (
    echo Installer not found. Downloading...
    echo.
    echo Opening PostgreSQL download page...
    start https://www.postgresql.org/download/windows/
    echo.
    echo Please download PostgreSQL 15 and run the installer as Administrator.
)

echo.
pause
