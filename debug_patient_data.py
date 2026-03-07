"""
Debug script to check patient data in database.
"""

import sqlite3
import sys

sys.path.insert(0, 'backend')

from app.core.security import security_manager

# Connect to database
conn = sqlite3.connect('backend/depression_crm.db')
cursor = conn.cursor()

# Get all patients
cursor.execute("SELECT id, full_name, date_of_birth, age FROM patients LIMIT 5")
patients = cursor.fetchall()

print("=" * 80)
print("Patient Data in Database")
print("=" * 80)

for patient in patients:
    patient_id, full_name, dob, age = patient
    print(f"\nPatient ID: {patient_id}")
    print(f"Age: {age}")
    print(f"Full Name (encrypted): {full_name[:50]}...")
    print(f"DOB (encrypted): {dob[:50]}...")
    
    # Try to decrypt
    try:
        decrypted_name = security_manager.decrypt_data(full_name)
        print(f"Full Name (decrypted): {decrypted_name}")
    except Exception as e:
        print(f"Failed to decrypt name: {e}")
    
    try:
        decrypted_dob = security_manager.decrypt_data(dob)
        print(f"DOB (decrypted): {decrypted_dob}")
    except Exception as e:
        print(f"Failed to decrypt DOB: {e}")

conn.close()
