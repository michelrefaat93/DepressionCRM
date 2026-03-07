# Running Depression Analysis CRM Locally (Without Docker)

Since Docker is not available on your system, follow these steps to run the application locally.

## Prerequisites

✅ Python 3.12.9 - Installed
✅ Node.js 25.2.1 - Installed
⚠️ PostgreSQL - Need to install or use SQLite for development
⚠️ Redis - Optional for development

## Quick Start (Development Mode)

### Option 1: Using SQLite (Easiest - No Database Setup)

#### 1. Backend Setup

```powershell
# Navigate to backend
cd depression-analysis-crm\backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
.\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set environment to use SQLite
$env:DATABASE_URL="sqlite:///./depression_crm.db"
$env:REDIS_URL="redis://localhost:6379/0"  # Optional
$env:SECRET_KEY="dev-secret-key-change-in-production"
$env:JWT_SECRET_KEY="dev-jwt-secret-key"

# Run database migrations
alembic upgrade head

# Start backend server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend will be available at: http://localhost:8000
API Docs: http://localhost:8000/docs

#### 2. Frontend Setup (New Terminal)

```powershell
# Navigate to frontend
cd depression-analysis-crm\frontend

# Install dependencies
npm install

# Start development server
npm start
```

Frontend will be available at: http://localhost:3000

### Option 2: Using PostgreSQL (Production-like)

#### 1. Install PostgreSQL

Download and install from: https://www.postgresql.org/download/windows/

#### 2. Create Database

```powershell
# Open psql
psql -U postgres

# Create database
CREATE DATABASE depression_crm;
\q
```

#### 3. Backend Setup

```powershell
cd depression-analysis-crm\backend

# Create and activate virtual environment
python -m venv venv
.\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables
$env:DATABASE_URL="postgresql://postgres:your_password@localhost:5432/depression_crm"
$env:SECRET_KEY="dev-secret-key-change-in-production"
$env:JWT_SECRET_KEY="dev-jwt-secret-key"

# Run migrations
alembic upgrade head

# Start server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 4. Frontend Setup (Same as Option 1)

## Accessing the Application

Once both servers are running:

1. **Frontend**: http://localhost:3000
2. **Backend API**: http://localhost:8000
3. **API Documentation**: http://localhost:8000/docs
4. **API Redoc**: http://localhost:8000/redoc

## Default Test User

You'll need to register a user through the UI or create one via the API.

## Troubleshooting

### Backend Issues

**Port 8000 already in use:**
```powershell
# Use a different port
uvicorn app.main:app --reload --port 8001
```

**Database connection error:**
- Check PostgreSQL is running
- Verify DATABASE_URL is correct
- For SQLite, ensure the path is writable

**Module not found:**
```powershell
# Reinstall dependencies
pip install -r requirements.txt
```

### Frontend Issues

**Port 3000 already in use:**
- The app will prompt to use a different port
- Or set PORT environment variable: `$env:PORT=3001`

**npm install fails:**
```powershell
# Clear cache and retry
npm cache clean --force
npm install
```

**API connection error:**
- Ensure backend is running on port 8000
- Check `package.json` proxy setting

## Development Tips

### Hot Reload

Both servers support hot reload:
- **Backend**: Changes to Python files auto-reload
- **Frontend**: Changes to React files auto-reload

### Environment Variables

Create `.env` files for persistent configuration:

**Backend (.env)**:
```env
DATABASE_URL=sqlite:///./depression_crm.db
SECRET_KEY=dev-secret-key
JWT_SECRET_KEY=dev-jwt-secret-key
ENVIRONMENT=development
```

**Frontend (.env)**:
```env
REACT_APP_API_URL=http://localhost:8000/api/v1
```

### Running Tests

**Backend tests:**
```powershell
cd backend
pytest
pytest --cov=app tests/  # With coverage
```

**Frontend tests:**
```powershell
cd frontend
npm test
```

## Stopping the Application

Press `Ctrl+C` in each terminal window to stop the servers.

## Next Steps

1. Register a new user account
2. Create test patients
3. Try text and voice analysis features
4. Explore the dashboard and reports

## Installing Docker (Optional)

If you want to use Docker in the future:

1. Download Docker Desktop for Windows: https://www.docker.com/products/docker-desktop
2. Install and restart your computer
3. Run: `docker-compose up` from the project root

## Need Help?

- Check logs in the terminal windows
- Review API documentation at http://localhost:8000/docs
- Check PROJECT_STATUS.md for feature details
- Review DEVELOPMENT.md for more development info
