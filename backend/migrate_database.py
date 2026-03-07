"""
Database migration script to add missing columns.

This script adds the consent_analysis column to the patients table
if it doesn't exist.
"""

import sqlite3
import os

# Database path
DB_PATH = "depression_crm.db"

def migrate_database():
    """Add missing columns to the database."""
    
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Check if consent_analysis column exists
        cursor.execute("PRAGMA table_info(patients)")
        columns = [row[1] for row in cursor.fetchall()]
        
        print(f"Current columns in patients table: {columns}")
        
        # Add missing consent columns if they don't exist
        consent_columns = [
            'consent_analysis',
            'consent_storage',
            'consent_export'
        ]
        
        for column in consent_columns:
            if column not in columns:
                print(f"Adding column: {column}")
                cursor.execute(f"ALTER TABLE patients ADD COLUMN {column} VARCHAR(10)")
                print(f"✅ Added column: {column}")
            else:
                print(f"✓ Column already exists: {column}")
        
        conn.commit()
        print("\n✅ Database migration completed successfully!")
        
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    print("Starting database migration...")
    migrate_database()
