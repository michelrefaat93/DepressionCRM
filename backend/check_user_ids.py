import sqlite3

conn = sqlite3.connect('depression_crm.db')
cursor = conn.cursor()

cursor.execute('SELECT id, email FROM users LIMIT 5')
users = cursor.fetchall()

print('User IDs:')
if users:
    for row in users:
        print(f'  ID: {row[0]}')
        print(f'  Email: {row[1]}')
        print(f'  ID Length: {len(row[0])}')
        print(f'  ID Type: {type(row[0])}')
        print()
else:
    print('  No users found')

conn.close()
