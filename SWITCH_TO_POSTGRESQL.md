# 🚀 Switch to PostgreSQL - Complete Guide

## Why Switch?

Your current SQLite database has been causing issues with:
- ❌ Data corruption during concurrent access
- ❌ Encryption/decryption problems
- ❌ Limited scalability

PostgreSQL will solve these problems:
- ✅ Robust concurrent access
- ✅ Better data integrity
- ✅ Production-ready
- ✅ No corruption issues

---

## Quick Start (3 Steps)

### Step 1: Install PostgreSQL

**Option A: Windows Installer**
1. Download: https://www.postgresql.org/download/windows/
2. Run installer
3. Set password for `postgres` user (remember this!)
4. Keep default port: 5432

**Option B: Docker (Easier)**
```bash
docker run --name postgres-crm -e POSTGRES_PASSWORD=postgres -p 5432:5432 -d postgres:15
```

### Step 2: Configure Backend

1. Copy the PostgreSQL config:
```bash
cd depression-analysis-crm/backend
copy .env.postgresql .env
```

2. Edit `.env` and update the password if needed:
```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/depression_crm
```

3. Install PostgreSQL driver:
```bash
pip install psycopg2-binary
```

### Step 3: Setup Database

```bash
cd depression-analysis-crm/backend
python setup_postgresql.py
```

This creates:
- ✅ Database
- ✅ All tables
- ✅ Test user (testuser@example.com / TestPass123!)
- ✅ 4 test patients

---

## Verify It Works

### Test 1: Check Database
```bash
cd depression-analysis-crm/backend
python -c "from app.core.database import engine; engine.connect(); print('✅ Connected!')"
```

### Test 2: Check Data
```bash
cd depression-analysis-crm
python quick_test.py
```

Should show 4 patients with names.

### Test 3: Start Backend
```bash
cd depression-analysis-crm/backend
python -m uvicorn app.main:app --reload
```

Should start without errors.

### Test 4: Test Frontend
1. Go to http://localhost:3000
2. Login: testuser@example.com / TestPass123!
3. Check Patients page
4. Check Text/Voice Analysis dropdowns

---

## What Gets Created

### Database: `depression_crm`

### Tables:
1. **users** - User accounts and authentication
2. **patients** - Patient records (encrypted)
3. **text_analyses** - Text analysis results
4. **voice_analyses** - Voice analysis results
5. **audit_logs** - Security and access logs
6. **model_versions** - ML model tracking
7. **security_events** - Security incidents
8. **user_sessions** - Active user sessions

### Initial Data:
- 1 test user (doctor role)
- 4 test patients with encrypted data

---

## Configuration Details

### Database URL Format:
```
postgresql://username:password@host:port/database_name
```

### Examples:
```env
# Local PostgreSQL
DATABASE_URL=postgresql://postgres:mypassword@localhost:5432/depression_crm

# Docker PostgreSQL
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/depression_crm

# Remote PostgreSQL
DATABASE_URL=postgresql://user:pass@192.168.1.100:5432/depression_crm

# With SSL (production)
DATABASE_URL=postgresql://user:pass@host:5432/dbname?sslmode=require
```

### Pool Settings:
```env
DATABASE_POOL_SIZE=10          # Persistent connections
DATABASE_MAX_OVERFLOW=20       # Extra connections when busy
DATABASE_POOL_TIMEOUT=30       # Wait time for connection
```

---

## Troubleshooting

### Problem: "could not connect to server"

**Check PostgreSQL is running:**
```bash
# Windows
services.msc → Look for PostgreSQL

# Docker
docker ps
docker start postgres-crm
```

### Problem: "password authentication failed"

**Reset password:**
```bash
# Connect to PostgreSQL
psql -U postgres

# Change password
ALTER USER postgres PASSWORD 'newpassword';
\q
```

Then update `.env`:
```env
DATABASE_URL=postgresql://postgres:newpassword@localhost:5432/depression_crm
```

### Problem: "database does not exist"

**Create manually:**
```bash
psql -U postgres
CREATE DATABASE depression_crm;
\q
```

Then run setup again:
```bash
python setup_postgresql.py
```

### Problem: "psycopg2 not installed"

```bash
pip install psycopg2-binary
```

### Problem: "relation does not exist"

Tables not created. Run:
```bash
python setup_postgresql.py
```

---

## Migration from SQLite

### Option 1: Fresh Start (Recommended)

1. Backup SQLite if needed:
```bash
copy backend\depression_crm.db backend\depression_crm.db.backup
```

2. Setup PostgreSQL (steps above)

3. You'll have fresh test data

4. Start using PostgreSQL

### Option 2: Keep SQLite as Backup

1. Rename SQLite database:
```bash
move backend\depression_crm.db backend\depression_crm.db.old
```

2. Setup PostgreSQL

3. Keep SQLite file as backup

---

## Advantages of PostgreSQL

### vs SQLite:

| Feature | SQLite | PostgreSQL |
|---------|--------|------------|
| Concurrent Users | Limited | Excellent |
| Data Integrity | Good | Excellent |
| Scalability | Limited | Excellent |
| Corruption Risk | Higher | Lower |
| Production Ready | No | Yes |
| Backup/Restore | File copy | Built-in tools |
| Performance | Good for small | Excellent for all |

---

## Backup & Maintenance

### Backup Database:
```bash
pg_dump -U postgres depression_crm > backup.sql
```

### Restore Database:
```bash
psql -U postgres depression_crm < backup.sql
```

### Automated Backup (Windows Task Scheduler):
```batch
@echo off
set BACKUP_DIR=C:\backups\depression_crm
set TIMESTAMP=%date:~-4,4%%date:~-10,2%%date:~-7,2%
pg_dump -U postgres depression_crm > %BACKUP_DIR%\backup_%TIMESTAMP%.sql
```

---

## Production Deployment

### Using Docker Compose:

Create `docker-compose.yml`:
```yaml
version: '3.8'

services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: depression_crm
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

  backend:
    build: ./backend
    environment:
      DATABASE_URL: postgresql://postgres:${DB_PASSWORD}@postgres:5432/depression_crm
    depends_on:
      - postgres

volumes:
  postgres_data:
```

Run:
```bash
docker-compose up -d
```

---

## Files Created

1. **setup_postgresql.py** - Automated setup script
2. **.env.postgresql** - PostgreSQL configuration template
3. **POSTGRESQL_SETUP_GUIDE.md** - Detailed guide
4. **setup_postgres.bat** - Windows setup script
5. **SWITCH_TO_POSTGRESQL.md** - This file

---

## Next Steps

1. ✅ Install PostgreSQL (Windows installer or Docker)
2. ✅ Copy `.env.postgresql` to `.env`
3. ✅ Update password in `.env`
4. ✅ Run `pip install psycopg2-binary`
5. ✅ Run `python setup_postgresql.py`
6. ✅ Restart backend
7. ✅ Test with `python quick_test.py`
8. ✅ Test frontend at http://localhost:3000

---

## Support

If you need help:

1. Check **POSTGRESQL_SETUP_GUIDE.md** for detailed instructions
2. Check PostgreSQL logs
3. Verify connection with `psql -U postgres`
4. Test Python connection
5. Check firewall settings

---

**PostgreSQL will eliminate your database corruption issues!**

