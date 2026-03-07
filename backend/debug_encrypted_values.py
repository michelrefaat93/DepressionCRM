#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.security import security_manager
from app.core.database import get_db
from app.models.patient import Patient

# Debug encrypted values
print("Debugging encrypted values...")

try:
    # Test encryption of "false"
    encrypted_false_new = security_manager.encrypt_data("false")
    print(f"New encrypted 'false': {encrypted_false_new}")
    
    # The old encrypted false value from patient service
    old_encrypted_false = "Z0FBQUFBQnBkTUItQzF6TVFUcXIyVlpkT1l5UlI2TFNlNVZreFZKWnMxVGtzb1pDQ1gwUDgxUlFXeUFIc2F5UkRSSkVXNXBtWU42a0tMTzBtdENtV0E1aDRjSjJMR3BiRWc9PQ=="
    print(f"Old encrypted 'false': {old_encrypted_false}")
    
    # Try to decrypt the old value
    try:
        decrypted_old = security_manager.decrypt_data(old_encrypted_false)
        print(f"Old value decrypts to: {repr(decrypted_old)}")
    except Exception as e:
        print(f"Failed to decrypt old value: {e}")
    
    # Check what's actually in the database
    db = next(get_db())
    patients = db.query(Patient).all()
    print(f"\nFound {len(patients)} patients in database")
    
    for i, patient in enumerate(patients):
        print(f"\nPatient {i+1}:")
        print(f"  ID: {patient.id}")
        print(f"  is_deleted (raw): {repr(patient.is_deleted)}")
        
        # Try to decrypt the is_deleted value
        try:
            decrypted_is_deleted = security_manager.decrypt_data(patient.is_deleted)
            print(f"  is_deleted decrypts to: {repr(decrypted_is_deleted)}")
        except Exception as e:
            print(f"  Failed to decrypt is_deleted: {e}")
    
    db.close()

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()

print("\nDebug complete!")