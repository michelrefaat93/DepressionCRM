"""
Fix all encrypted columns that are too small
"""
from app.core.database import engine
from sqlalchemy import text

# SQL to fix all the columns
sql = text("""
-- Fix audit_logs table (already done, but including for completeness)
ALTER TABLE audit_logs 
ALTER COLUMN phi_accessed TYPE VARCHAR(255),
ALTER COLUMN consent_verified TYPE VARCHAR(255);

-- Fix patients table
ALTER TABLE patients
ALTER COLUMN consent_research TYPE VARCHAR(255),
ALTER COLUMN consent_data_sharing TYPE VARCHAR(255),
ALTER COLUMN is_deleted TYPE VARCHAR(255);

-- Fix text_analyses table  
ALTER TABLE text_analyses
ALTER COLUMN word_count TYPE VARCHAR(255);

-- Fix voice_analyses table (if it has similar issues)
ALTER TABLE voice_analyses
ALTER COLUMN duration_seconds TYPE VARCHAR(255);
""")

print("Fixing all encrypted columns...")
with engine.connect() as conn:
    conn.execute(sql)
    conn.commit()
    print("✅ All columns fixed successfully!")
