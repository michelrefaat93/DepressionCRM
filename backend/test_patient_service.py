#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.database import get_db
from app.services.patient_service import get_patient_service

# Test patient service with fresh data
db = next(get_db())

print("Testing patient service with fresh encrypted data...")

try:
    patient_service = get_patient_service(db)
    
    # Test search functionality
    print("Testing patient search...")
    patients, count = patient_service.search_patients("d5ae96a1-11be-489c-8cbb-8fe16cd50490")
    print(f"✓ Found {count} patients in search")
    
    if patients:
        for p in patients:
            print(f"  - {p.full_name} (Age: {p.age}, Email: {p.email})")
            print(f"    ID: {p.id}")
            print(f"    Phone: {p.phone}")
            print(f"    Research consent: {p.consent_research}")
            print(f"    Data sharing consent: {p.consent_data_sharing}")
    else:
        print("  No patients found!")
    
    # Test individual patient retrieval
    if patients:
        print(f"\nTesting individual patient retrieval...")
        first_patient = patients[0]
        retrieved_patient = patient_service.get_patient_by_id(
            patient_id=str(first_patient.id),
            user_id="d5ae96a1-11be-489c-8cbb-8fe16cd50490",
            decrypt_data=True
        )
        
        if retrieved_patient:
            print(f"✓ Retrieved patient: {retrieved_patient.full_name}")
            print(f"  Date of birth: {retrieved_patient.date_of_birth}")
            print(f"  Age: {retrieved_patient.age}")
            print(f"  Email: {retrieved_patient.email}")
            print(f"  Phone: {retrieved_patient.phone}")
            print(f"  Address: {retrieved_patient.address}")
        else:
            print("✗ Failed to retrieve patient")

except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()

print("\nPatient service test complete!")