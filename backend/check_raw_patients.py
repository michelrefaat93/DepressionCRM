#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.database import get_db
from app.models.patient import Patient

# Check raw patient data without decryption
db = next(get_db())

print("Checking raw patient data (no decryption)...")

try:
    patients = db.query(Patient).all()
    print(f'Found {len(patients)} patients in database')

    for i, patient in enumerate(patients):
        print(f'\nPatient {i+1}:')
        print(f'  ID: {patient.id}')
        print(f'  full_name (raw): {repr(patient.full_name)}')
        print(f'  date_of_birth (raw): {repr(patient.date_of_birth)}')
        print(f'  age: {patient.age}')
        print(f'  email (raw): {repr(patient.email)}')
        print(f'  phone (raw): {repr(patient.phone)}')
        print(f'  consent_research (raw): {repr(patient.consent_research)}')
        print(f'  consent_data_sharing (raw): {repr(patient.consent_data_sharing)}')
        print(f'  is_deleted (raw): {repr(patient.is_deleted)}')

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()

print("\nRaw patient data check complete!")