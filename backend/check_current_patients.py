#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.database import get_db
from app.models.patient import Patient

# Check current patient data
db = next(get_db())

print("Checking current patient data...")

try:
    patients = db.query(Patient).all()
    print(f'Found {len(patients)} patients in database')

    for i, patient in enumerate(patients):
        print(f'\nPatient {i+1}:')
        print(f'  ID: {patient.id}')
        print(f'  full_name: {repr(patient.full_name)}')
        print(f'  date_of_birth: {repr(patient.date_of_birth)}')
        print(f'  age: {patient.age}')
        print(f'  email: {repr(patient.email)}')
        print(f'  is_deleted: {repr(patient.is_deleted)}')
        print(f'  consent_research: {repr(patient.consent_research)}')
        print(f'  consent_data_sharing: {repr(patient.consent_data_sharing)}')

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()

print("\nPatient data check complete!")