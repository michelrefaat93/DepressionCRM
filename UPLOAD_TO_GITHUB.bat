@echo off
echo ========================================
echo Upload Depression CRM to GitHub
echo ========================================
echo.

REM Check if we're in the right directory
if not exist ".git" (
    echo ERROR: Not in the depression-analysis-crm directory!
    echo Please run this script from the depression-analysis-crm folder.
    pause
    exit /b 1
)

echo Your GitHub repository:
echo https://github.com/michealrefaat93-star/depression-analysis-crm
echo.
echo You need a Personal Access Token to upload.
echo.
echo To get your token:
echo 1. Go to: https://github.com/settings/tokens/new
echo 2. Note: CRM Upload
echo 3. Expiration: 30 days
echo 4. Check: repo (full control)
echo 5. Click Generate token
echo 6. Copy the token (starts with ghp_...)
echo.
echo Opening token page in browser...
start https://github.com/settings/tokens/new
echo.
echo ========================================
echo.

set /p TOKEN="Paste your token here and press Enter: "

if "%TOKEN%"=="" (
    echo ERROR: No token provided!
    pause
    exit /b 1
)

echo.
echo Setting remote URL with token...
git remote set-url origin https://%TOKEN%@github.com/michealrefaat93-star/depression-analysis-crm.git

echo.
echo Pushing to GitHub...
echo This may take a few minutes...
echo.
git push -u origin main

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================
    echo SUCCESS! Your CRM is now on GitHub!
    echo ========================================
    echo.
    echo Repository URL:
    echo https://github.com/michealrefaat93-star/depression-analysis-crm
    echo.
    echo Removing token from URL for security...
    git remote set-url origin https://github.com/michealrefaat93-star/depression-analysis-crm.git
    echo.
    echo Done! Your repository is ready.
    echo.
) else (
    echo.
    echo ========================================
    echo UPLOAD FAILED!
    echo ========================================
    echo.
    echo Possible reasons:
    echo - Invalid token
    echo - Token doesn't have 'repo' permission
    echo - Repository doesn't exist on GitHub
    echo - Network connection issue
    echo.
    echo Please check and try again.
    echo.
)

pause
