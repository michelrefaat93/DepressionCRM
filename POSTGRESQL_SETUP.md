# PostgreSQL Setup Guide for Depression Analysis CRM

## Option 1: Using Docker (Recommended)

### 1. Start PostgreSQL with Docker Compose

```bash
cd depression-analysis-crm
docker-compose up -d postgres
```

This will start PostgreSQL on port 5432 with:
- Database: `depression_crm`
- Username: `postgres`
- Password: `postgres123`

### 2. Verify PostgreSQL is Running

```bash
docker ps
```

You should see the postgres container running.

### 3. Update Backend .env File

The `.env` file should already have:
```
DATABASE_URL=postgresql://postgres:postgres123@localhost:5432/depression_crm
```

## Option 2: Local PostgreSQL Installation

### 1. Install PostgreSQL

**Windows:**
- Download from: https://www.postgresql.org/download/windows/
- Run the installer
- Set password for postgres user
- Default port: 5432

**Mac:**
```bash
brew install postgresql
brew services start postgresql
```

**Linux:**
```bash
sudo apt-get update
sudo apt-get install postgresql postgresql-contrib
sudo systemctl start postgresql
```

### 2. Create Database

```bash
# Connect to PostgreSQL
psql -U postgres

# Create database
CREATE DATABASE depression_crm;

# Create user (optional)
CREATE USER crm_user WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE depression_crm TO crm_user;

# Exit
\q
```

### 3. Update Backend .env File

```
DATABASE_URL=postgresql://postgres:your_password@localhost:5432/depression_crm
```

Or if you created a custom user:
```
DATABASE_URL=postgresql://crm_user:your_password@localhost:5432/depression_crm
```

## Initialize Database Schema

### 1. Navigate to Backend Directory

```bash
cd depression-analysis-crm/backend
```

### 2. Activate Virtual Environment

**Windows:**
```bash
venv\Scripts\activate
```

**Mac/Linux:**
```bash
source venv/bin/activate
```

### 3. Run Database Migrations

```bash
# Create initial migration
alembic revision --autogenerate -m "Initial schema"

# Apply migrations
alembic upgrade head
```

Or use the create_tables script:
```bash
python create_tables.py
```

## Verify Database Connection

### Test Connection Script

Create a file `test_db_connection.py`:

```python
from app.core.database import engine, SessionLocal
from sqlalchemy import text

def test_connection():
    try:
        # Test connection
        with engine.connect() as conn:
            result = conn.execute(text("SELECT version();"))
            version = result.fetchone()
            print(f"✓ Connected to PostgreSQL: {version[0]}")
        
        # Test session
        db = SessionLocal()
        print("✓ Database session created successfully")
        db.close()
        
        print("\n✓ Database connection successful!")
        return True
    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        return False

if __name__ == "__main__":
    test_connection()
```

Run it:
```bash
python test_db_connection.py
```

## Troubleshooting

### Connection Refused

1. Check if PostgreSQL is running:
   ```bash
   # Docker
   docker ps
   
   # Local installation
   # Windows
   services.msc  # Look for PostgreSQL service
   
   # Mac
   brew services list
   
   # Linux
   sudo systemctl status postgresql
   ```

2. Check port 5432 is not blocked:
   ```bash
   netstat -an | findstr 5432  # Windows
   netstat -an | grep 5432     # Mac/Linux
   ```

### Authentication Failed

1. Verify credentials in `.env` file
2. Check PostgreSQL pg_hba.conf for authentication settings
3. Try connecting with psql:
   ```bash
   psql -U postgres -d depression_crm
   ```

### Database Does Not Exist

```bash
# Connect to PostgreSQL
psql -U postgres

# List databases
\l

# Create if missing
CREATE DATABASE depression_crm;
```

## Next Steps

After PostgreSQL is set up:

1. **Start the Backend:**
   ```bash
   cd depression-analysis-crm/backend
   python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Start the Frontend:**
   ```bash
   cd depression-analysis-crm/frontend
   npm start
   ```

3. **Access the Application:**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Docs: http://localhost:8000/docs

## Production Deployment

For production with Docker:

```bash
cd depression-analysis-crm
docker-compose -f docker-compose.prod.yml up -d
```

This will start:
- PostgreSQL database
- Backend API
- Frontend (served by Nginx)
- Redis cache

Access at: https://localhost (with SSL)
