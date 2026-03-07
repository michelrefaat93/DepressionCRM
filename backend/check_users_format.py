#!/usr/bin/env python3

import sqlite3

conn = sqlite3.connect('depression_crm.db')
cursor = conn.cursor()

# Check users table structure
cursor.execute("PRAGMA table_info(users)")
columns = cursor.fetchall()
print("Users table structure:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")

# Check actual user IDs
cursor.execute('SELECT id, email FROM users LIMIT 5')
users = cursor.fetchall()

print('\nUser IDs in database:')
if users:
    for row in users:
        print(f'  ID: {row[0]} (type: {type(row[0])}, length: {len(str(row[0]))}), Email: {row[1]}')
else:
    print('  No users found')

conn.close()