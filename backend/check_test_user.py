#!/usr/bin/env python3

import sqlite3

conn = sqlite3.connect('depression_crm.db')
cursor = conn.cursor()

# Find the test user
cursor.execute('SELECT id, email FROM users WHERE email = ?', ('test@example.com',))
user = cursor.fetchone()

if user:
    print(f"Test user found:")
    print(f"  ID: {user[0]} (type: {type(user[0])}, length: {len(str(user[0]))})")
    print(f"  Email: {user[1]}")
    
    # Check if this ID exists in patients table
    cursor.execute('SELECT COUNT(*) FROM patients WHERE created_by = ?', (user[0],))
    patient_count = cursor.fetchone()[0]
    print(f"\nPatients created by this user: {patient_count}")
    
    # Check what format the JWT token should have
    print(f"\nJWT token user_id should be: {user[0]}")
    print(f"With hyphens: {user[0][:8]}-{user[0][8:12]}-{user[0][12:16]}-{user[0][16:20]}-{user[0][20:]}")
else:
    print("Test user not found")

conn.close()