import sqlite3

conn = sqlite3.connect('backend/depression_crm.db')
cursor = conn.cursor()

cursor.execute('SELECT COUNT(*) FROM patients')
total = cursor.fetchone()[0]
print(f'Total patients: {total}')

cursor.execute('SELECT COUNT(*) FROM patients WHERE full_name IS NOT NULL AND full_name != ""')
with_names = cursor.fetchone()[0]
print(f'Patients with names: {with_names}')

cursor.execute('SELECT COUNT(*) FROM patients WHERE full_name IS NULL OR full_name = ""')
without_names = cursor.fetchone()[0]
print(f'Patients without names: {without_names}')

conn.close()
