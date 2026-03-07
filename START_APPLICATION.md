# Quick Start Guide - Depression Analysis CRM

## Prerequisites Check

Before starting, ensure you have:
- ✓ Python 3.8+ installed
- ✓ Node.js 14+ and npm installed
- ✓ PostgreSQL running (see POSTGRESQL_SETUP.md)
- ✓ Virtual environment activated

## Quick Start (Development Mode)

### Option 1: Using PowerShell Scripts (Windows)

```powershell
# Start Backend
.\start-backend.ps1

# In a new terminal, start Frontend
.\start-frontend.ps1
```

### Option 2: Manual Start

#### 1. Start Backend

```bash
# Navigate to backend
cd depression-analysis-crm/backend

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

# Install dependencies (if not done)
pip install -r requirements.txt

# Start the server
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend will be available at:
- API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Health Check: http://localhost:8000/health

#### 2. Start Frontend

```bash
# Open a new terminal
cd depression-analysis-crm/frontend

# Install dependencies (if not done)
npm install

# Start development server
npm start
```

Frontend will be available at:
- Application: http://localhost:3000

## Using Docker (Production-like)

### Start All Services

```bash
cd depression-analysis-crm
docker-compose up -d
```

This starts:
- PostgreSQL (port 5432)
- Redis (port 6379)
- Backend API (port 8000)
- Frontend (port 3000)

### Check Status

```bash
docker-compose ps
```

### View Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f backend
docker-compose logs -f frontend
```

### Stop Services

```bash
docker-compose down
```

## First Time Setup

### 1. Create Admin User

```bash
cd depression-analysis-crm/backend
python create_admin_user.py
```

Or use the API:
```bash
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@example.com",
    "password": "SecurePassword123!",
    "first_name": "Admin",
    "last_name": "User",
    "role": "admin"
  }'
```

### 2. Login to Application

1. Open http://localhost:3000
2. Click "Login"
3. Enter credentials:
   - Email: admin@example.com
   - Password: SecurePassword123!

### 3. Create Test Patient

1. Navigate to "Patients" page
2. Click "Add New Patient"
3. Fill in patient details
4. Click "Save"

### 4. Run Text Analysis

1. Navigate to "Text Analysis" page
2. Select a patient
3. Enter text (20-150 words)
4. Click "Analyze"
5. View results

### 5. Run Voice Analysis

1. Navigate to "Voice Analysis" page
2. Select a patient
3. Click "Start Recording"
4. Speak for 5-30 seconds
5. Click "Stop Recording"
6. Click "Analyze"
7. View results

## Environment Variables

### Backend (.env)

```env
# Database
DATABASE_URL=postgresql://postgres:postgres123@localhost:5432/depression_crm

# Security
SECRET_KEY=your-secret-key-here-change-in-production
ENCRYPTION_KEY=your-encryption-key-here-change-in-production

# Server
DEBUG=True
ENVIRONMENT=development
TESTING=False

# CORS
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

# Redis (optional)
REDIS_URL=redis://localhost:6379
REDIS_HOST=localhost
REDIS_PORT=6379

# AI Models
MODEL_PATH=./models
USE_GPU=False

# Logging
LOG_LEVEL=INFO
```

### Frontend (.env)

```env
REACT_APP_API_URL=http://localhost:8000
REACT_APP_ENVIRONMENT=development
```

## Troubleshooting

### Backend Won't Start

1. **Check PostgreSQL is running:**
   ```bash
   # Docker
   docker ps | grep postgres
   
   # Local
   psql -U postgres -c "SELECT version();"
   ```

2. **Check port 8000 is free:**
   ```bash
   # Windows
   netstat -ano | findstr :8000
   
   # Mac/Linux
   lsof -i :8000
   ```

3. **Check virtual environment:**
   ```bash
   which python  # Should point to venv
   pip list      # Should show installed packages
   ```

4. **Check logs:**
   ```bash
   # Look for error messages in terminal
   ```

### Frontend Won't Start

1. **Check Node.js version:**
   ```bash
   node --version  # Should be 14+
   npm --version
   ```

2. **Clear cache and reinstall:**
   ```bash
   rm -rf node_modules package-lock.json
   npm install
   ```

3. **Check port 3000 is free:**
   ```bash
   # Windows
   netstat -ano | findstr :3000
   
   # Mac/Linux
   lsof -i :3000
   ```

### Database Connection Issues

See POSTGRESQL_SETUP.md for detailed troubleshooting.

### CORS Errors

1. Check ALLOWED_ORIGINS in backend .env
2. Ensure frontend URL is included
3. Restart backend after changes

## Testing

### Run Backend Tests

```bash
cd depression-analysis-crm/backend
pytest tests/ -v
```

### Run Specific Test

```bash
pytest tests/test_patient_service.py -v
```

### Run Frontend Tests

```bash
cd depression-analysis-crm/frontend
npm test
```

## API Documentation

Once the backend is running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Default Credentials

**Admin User:**
- Email: admin@example.com
- Password: SecurePassword123!

**Test Doctor:**
- Email: doctor@example.com
- Password: SecurePassword123!

**Test Researcher:**
- Email: researcher@example.com
- Password: SecurePassword123!

## Next Steps

1. ✓ Start the application
2. ✓ Create admin user
3. ✓ Login to frontend
4. ✓ Create test patients
5. ✓ Run analyses
6. ✓ Generate reports
7. ✓ Explore dashboard

## Production Deployment

For production deployment, see:
- DEPLOYMENT.md - Full deployment guide
- docker-compose.prod.yml - Production configuration
- deploy.sh - Automated deployment script

## Support

For issues or questions:
1. Check logs in terminal
2. Review error messages
3. Check POSTGRESQL_SETUP.md
4. Check DEPLOYMENT.md
5. Review API documentation at /docs
