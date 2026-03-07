"""
Fix audit_logs table columns that are too small for encrypted data
"""
from app.core.database import engine
from sqlalchemy import text

# SQL to fix the columns
sql = text("""
ALTER TABLE audit_logs 
ALTER COLUMN phi_accessed TYPE VARCHAR(255),
ALTER COLUMN consent_verified TYPE VARCHAR(255);
""")

print("Fixing audit_logs table columns...")
with engine.connect() as conn:
    conn.execute(sql)
    conn.commit()
    print("✅ Columns fixed successfully!")
