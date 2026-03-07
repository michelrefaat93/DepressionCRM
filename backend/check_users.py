import sqlite3

conn = sqlite3.connect('depression_crm.db')
cursor = conn.cursor()

cursor.execute('SELECT email, role, is_active, created_at FROM users ORDER BY created_at DESC LIMIT 5')
users = cursor.fetchall()

print('Recent users:')
if users:
    for row in users:
        print(f'  Email: {row[0]}, Role: {row[1]}, Active: {row[2]}, Created: {row[3]}')
else:
    print('  No users found')

conn.close()
