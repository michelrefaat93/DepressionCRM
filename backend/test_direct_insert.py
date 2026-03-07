import sqlite3
import uuid
from app.core.security import security_manager

# Encrypt test data
encrypted_name = security_manager.encrypt_data("Test Patient")
encrypted_dob = security_manager.encrypt_data("1990-01-01")
encrypted_is_deleted = security_manager.encrypt_data("false")
encrypted_consent_research = security_manager.encrypt_data("false")
encrypted_consent_data_sharing = security_manager.encrypt_data("false")

print(f"Encrypted name: {encrypted_name}")
print(f"Encrypted name length: {len(encrypted_name)}")

# Connect to database
conn = sqlite3.connect('depression_crm.db')
cursor = conn.cursor()

# Insert directly
patient_id = str(uuid.uuid4()).replace('-', '')
cursor.execute("""
    INSERT INTO patients (
        id, full_name, date_of_birth, age, marital_status, employment_status,
        consent_research, consent_data_sharing, privacy_level, created_by, is_deleted
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (
    patient_id,
    encrypted_name,
    encrypted_dob,
    25,
    'SINGLE',
    'EMPLOYEE',
    encrypted_consent_research,
    encrypted_consent_data_sharing,
    'standard',
    '6f2f3915c4094486aa711adfc9c0041b',  # test user ID
    encrypted_is_deleted
))

conn.commit()

# Read it back
cursor.execute("SELECT id, full_name, age FROM patients WHERE id = ?", (patient_id,))
row = cursor.fetchone()

print(f"\nInserted patient:")
print(f"ID: {row[0]}")
print(f"Name (encrypted): {row[1]}")
print(f"Name length: {len(row[1])}")
print(f"Age: {row[2]}")

# Try to decrypt
if row[1]:
    decrypted = security_manager.decrypt_data(row[1])
    print(f"Name (decrypted): {decrypted}")
else:
    print("Name is empty!")

conn.close()
