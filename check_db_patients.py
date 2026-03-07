import sqlite3

conn = sqlite3.connect('backend/depression_crm.db')
cursor = conn.cursor()

cursor.execute('SELECT id, full_name, age, created_at FROM patients ORDER BY created_at DESC LIMIT 3')
patients = cursor.fetchall()

print("Recent Patients in Database:")
print("=" * 80)
for p in patients:
    print(f'ID: {p[0]}')
    print(f'Name (first 100 chars): {p[1][:100] if p[1] else "EMPTY"}')
    print(f'Age: {p[2]}')
    print(f'Created: {p[3]}')
    print('---')

conn.close()
