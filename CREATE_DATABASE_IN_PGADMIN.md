# 🐘 Create Database Using pgAdmin 4

Since the password authentication is having issues, let's create the database manually using pgAdmin 4 (which you already have open).

## Step 1: Create Database in pgAdmin 4

1. **In pgAdmin 4**, look at the left sidebar (Browser panel)

2. **Expand the tree:**
   - Click on "Servers" (if collapsed)
   - Click on "PostgreSQL 15" (if collapsed)
   - You should see "Databases"

3. **Create the database:**
   - Right-click on "Databases"
   - Select "Create" → "Database..."

4. **In the Create Database dialog:**
   - **Database name:** `depression_crm`
   - **Owner:** `postgres` (should be default)
   - **Encoding:** `UTF8` (should be default)
   - Click "Save"

5. **Verify:**
   - You should now see `depression_crm` in the Databases list

## Step 2: Update Password in .env File

The password might need to be URL-encoded. Let's try a different format:

Open `depression-analysis-crm/backend/.env` and try this:

```env
DATABASE_URL=postgresql://postgres:123456@127.0.0.1:5432/depression_crm
```

(Changed `localhost` to `127.0.0.1`)

## Step 3: Run Setup Script

Now run the setup script to create tables:

```cmd
cd depression-analysis-crm\backend
python setup_postgresql.py
```

## Alternative: Check Password in pgAdmin

If the above doesn't work, let's verify the password in pgAdmin:

1. **In pgAdmin 4:**
   - Right-click on "PostgreSQL 15"
   - Select "Properties"

2. **Go to "Connection" tab:**
   - Check the "Host name/address" (should be `localhost` or `127.0.0.1`)
   - Check the "Port" (should be `5432`)
   - Check the "Username" (should be `postgres`)

3. **Test the password:**
   - Right-click on "PostgreSQL 15"
   - Select "Disconnect Server"
   - Right-click again
   - Select "Connect Server"
   - Enter password: `123456`
   - If it connects, the password is correct!

## If Password Still Doesn't Work

### Option A: Reset Password in pgAdmin

1. Right-click "PostgreSQL 15" → "Properties"
2. Go to "Definition" tab
3. Enter new password: `postgres`
4. Confirm password: `postgres`
5. Click "Save"

Then update `.env`:
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/depression_crm
```

### Option B: Use pgAdmin Query Tool

If the database is created, we can create tables manually:

1. Right-click on `depression_crm` database
2. Select "Query Tool"
3. I'll provide SQL commands to create tables

## Next Steps

Once the database is created and password is working:

1. ✅ Database `depression_crm` exists
2. ✅ Run `python setup_postgresql.py` to create tables
3. ✅ Restart backend
4. ✅ Test system

---

**Let me know which step you're on and I'll help you proceed!**
