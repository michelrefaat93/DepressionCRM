# Start Backend Server Script
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "Depression Analysis CRM - Backend Setup" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host ""

# Navigate to backend directory
Set-Location -Path "$PSScriptRoot\backend"

# Check if virtual environment exists
if (-not (Test-Path "venv")) {
    Write-Host "Creating virtual environment..." -ForegroundColor Yellow
    python -m venv venv
}

# Activate virtual environment
Write-Host "Activating virtual environment..." -ForegroundColor Yellow
& ".\venv\Scripts\Activate.ps1"

# Check if dependencies are installed
if (-not (Test-Path "venv\Lib\site-packages\fastapi")) {
    Write-Host "Installing dependencies (this may take a few minutes)..." -ForegroundColor Yellow
    pip install -r requirements.txt
}

# Set environment variables for development
Write-Host "Setting environment variables..." -ForegroundColor Yellow
$env:DATABASE_URL = "sqlite:///./depression_crm.db"
$env:SECRET_KEY = "dev-secret-key-please-change-in-production-min-32-chars"
$env:JWT_SECRET_KEY = "dev-jwt-secret-key-please-change-in-production"
$env:ENVIRONMENT = "development"
$env:ALLOWED_ORIGINS = '["http://localhost:3000","http://localhost:3001"]'

# Check if database exists, if not run migrations
if (-not (Test-Path "depression_crm.db")) {
    Write-Host "Setting up database..." -ForegroundColor Yellow
    alembic upgrade head
}

Write-Host ""
Write-Host "=========================================" -ForegroundColor Green
Write-Host "Starting Backend Server..." -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Backend API: http://localhost:8000" -ForegroundColor Cyan
Write-Host "API Docs: http://localhost:8000/docs" -ForegroundColor Cyan
Write-Host ""
Write-Host "Press Ctrl+C to stop the server" -ForegroundColor Yellow
Write-Host ""

# Start the server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
