#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.database import get_db
from app.services.patient_service import get_patient_service
from app.core.security import security_manager

# Test encryption/decryption
db = next(get_db())
patient_service = get_patient_service(db)

print("Testing encryption/decryption...")

# Test basic encryption
test_data = "John Doe"
encrypted = security_manager.encrypt_data(test_data)
print(f"Original: {test_data}")
print(f"Encrypted: {encrypted}")

try:
    decrypted = security_manager.decrypt_data(encrypted)
    print(f"Decrypted: {decrypted}")
    print(f"Match: {test_data == decrypted}")
except Exception as e:
    print(f"Decryption failed: {e}")

# Test with patient data
print("\nTesting patient data...")
try:
    patients, count = patient_service.search_patients('d5ae96a1-11be-489c-8cbb-8fe16cd50490')
    print(f"Found {count} patients")
    
    if patients:
        patient = patients[0]
        print(f"Patient ID: {patient.id}")
        print(f"Full name (encrypted): {patient.full_name}")
        
        # Try manual decryption
        if patient.full_name and patient.full_name != "[DECRYPTION_ERROR]":
            try:
                decrypted_name = security_manager.decrypt_data(patient.full_name)
                print(f"Manually decrypted name: {decrypted_name}")
            except Exception as e:
                print(f"Manual decryption failed: {e}")
                import traceback
                traceback.print_exc()
        
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()

db.close()