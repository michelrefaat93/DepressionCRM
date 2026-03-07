"""
Reset test user - delete old one and create fresh.
"""
import sqlite3
from app.core.security import security_manager

# Delete old test user
conn = sqlite3.connect('depression_crm.db')
cursor = conn.cursor()

cursor.execute("DELETE FROM users WHERE email = 'test@example.com'")
deleted = cursor.rowcount
conn.commit()
print(f"Deleted {deleted} old test user(s)")

# Create new test user
email = "test@example.com"
password = "TestPassword123!"
first_name = "Test"
last_name = "User"
role = "DOCTOR"  # Must be uppercase to match UserRole enum

# Hash password
password_hash = security_manager.hash_password(password)

# Encrypt PII
encrypted_first_name = security_manager.encrypt_data(first_name)
encrypted_last_name = security_manager.encrypt_data(last_name)

# Insert user
import uuid
from datetime import datetime

user_id = str(uuid.uuid4()).replace('-', '')
created_at = datetime.utcnow().isoformat()

cursor.execute("""
    INSERT INTO users (id, email, password_hash, role, first_name, last_name, is_active, email_verified, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (user_id, email, password_hash, role, encrypted_first_name, encrypted_last_name, 1, 0, created_at))

conn.commit()
print(f"\nCreated new test user:")
print(f"  Email: {email}")
print(f"  Password: {password}")
print(f"  Role: {role}")
print(f"  ID: {user_id}")

# Verify
cursor.execute("SELECT id, email, role, is_active FROM users WHERE email = ?", (email,))
user = cursor.fetchone()
if user:
    print(f"\n✓ Verified: User exists in database")
    print(f"  ID: {user[0]}")
    print(f"  Email: {user[1]}")
    print(f"  Role: {user[2]}")
    print(f"  Active: {user[3]}")
else:
    print("\n✗ Error: User not found after creation")

conn.close()
