#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.database import get_db
from app.models.patient import Patient
from app.core.security import security_manager

# Create completely fresh patients by manually handling the database
db = next(get_db())

print("Creating fresh patients with manual encryption...")

try:
    # Delete all existing patients to start completely fresh
    deleted_count = db.query(Patient).delete()
    db.commit()
    print(f"✓ Deleted {deleted_count} existing patients")
    
    # Test encryption directly
    print("\nTesting encryption directly...")
    test_name = "John Doe"
    encrypted_name = security_manager.encrypt_data(test_name)
    decrypted_name = security_manager.decrypt_data(encrypted_name)
    print(f"Original: {test_name}")
    print(f"Encrypted: {encrypted_name}")
    print(f"Decrypted: {decrypted_name}")
    print(f"Encryption working: {test_name == decrypted_name}")
    
    # Create patients manually with proper encryption
    import uuid
    from app.models.patient import MaritalStatus, EmploymentStatus
    
    test_patients = [
        {
            "full_name": "John Doe",
            "date_of_birth": "1990-01-15",
            "age": 34,
            "marital_status": "single",
            "employment_status": "employee",
            "phone": "+1-555-0123",
            "email": "john.doe@gmail.com",
            "address": "123 Main St, Anytown, USA",
            "emergency_contact_name": "Jane Doe",
            "emergency_contact_phone": "+1-555-0124",
            "medical_history": "No significant medical history",
            "current_medications": "None",
            "allergies": "None known",
            "consent_research": True,
            "consent_data_sharing": False,
            "privacy_level": "standard"
        },
        {
            "full_name": "Alice Smith",
            "date_of_birth": "1985-06-20",
            "age": 39,
            "marital_status": "married",
            "employment_status": "employee",
            "phone": "+1-555-0125",
            "email": "alice.smith@gmail.com",
            "address": "456 Oak Ave, Somewhere, USA",
            "emergency_contact_name": "Bob Smith",
            "emergency_contact_phone": "+1-555-0126",
            "medical_history": "Hypertension",
            "current_medications": "Lisinopril 10mg daily",
            "allergies": "Penicillin",
            "consent_research": True,
            "consent_data_sharing": True,
            "privacy_level": "standard"
        }
    ]
    
    created_patients = []
    for patient_data in test_patients:
        print(f"\nCreating patient: {patient_data['full_name']}...")
        
        # Generate unique patient ID
        patient_id = uuid.uuid4()
        
        # Encrypt sensitive fields manually
        encrypted_full_name = security_manager.encrypt_data(patient_data["full_name"])
        encrypted_dob = security_manager.encrypt_data(patient_data["date_of_birth"])
        encrypted_phone = security_manager.encrypt_data(patient_data["phone"])
        encrypted_email = security_manager.encrypt_data(patient_data["email"])
        encrypted_address = security_manager.encrypt_data(patient_data["address"])
        encrypted_emergency_name = security_manager.encrypt_data(patient_data["emergency_contact_name"])
        encrypted_emergency_phone = security_manager.encrypt_data(patient_data["emergency_contact_phone"])
        encrypted_medical_history = security_manager.encrypt_data(patient_data["medical_history"])
        encrypted_medications = security_manager.encrypt_data(patient_data["current_medications"])
        encrypted_allergies = security_manager.encrypt_data(patient_data["allergies"])
        encrypted_consent_research = security_manager.encrypt_data(str(patient_data["consent_research"]))
        encrypted_consent_sharing = security_manager.encrypt_data(str(patient_data["consent_data_sharing"]))
        encrypted_false = security_manager.encrypt_data("false")
        
        # Create patient record manually
        patient = Patient(
            id=patient_id,
            full_name=encrypted_full_name,
            date_of_birth=encrypted_dob,
            age=patient_data["age"],
            marital_status=MaritalStatus(patient_data["marital_status"]),
            employment_status=EmploymentStatus(patient_data["employment_status"]),
            phone=encrypted_phone,
            email=encrypted_email,
            address=encrypted_address,
            emergency_contact_name=encrypted_emergency_name,
            emergency_contact_phone=encrypted_emergency_phone,
            medical_history=encrypted_medical_history,
            current_medications=encrypted_medications,
            allergies=encrypted_allergies,
            consent_research=encrypted_consent_research,
            consent_data_sharing=encrypted_consent_sharing,
            privacy_level=patient_data["privacy_level"],
            created_by=uuid.UUID("d5ae96a1-11be-489c-8cbb-8fe16cd50490"),  # Test user ID
            is_deleted=encrypted_false
        )
        
        # Save to database
        db.add(patient)
        db.commit()
        db.refresh(patient)
        
        created_patients.append(patient)
        print(f"✓ Created patient: {patient.id}")
        
        # Test immediate retrieval and decryption
        print(f"Testing decryption...")
        decrypted_name = security_manager.decrypt_data(patient.full_name)
        decrypted_email = security_manager.decrypt_data(patient.email)
        print(f"  Decrypted name: {decrypted_name}")
        print(f"  Decrypted email: {decrypted_email}")
    
    print(f"\n✓ Successfully created {len(created_patients)} test patients with proper encryption!")
    
    # Test raw data
    print("\nChecking raw database data...")
    for patient in created_patients:
        print(f"Patient {patient.id}:")
        print(f"  Raw full_name: {patient.full_name[:50]}...")
        print(f"  Raw email: {patient.email[:50]}...")

except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()

print("\nFresh patient creation complete!")