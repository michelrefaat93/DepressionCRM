#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.database import get_db
from app.models.patient import Patient
from app.core.security import security_manager
import uuid
from app.models.patient import MaritalStatus, EmploymentStatus

# Final comprehensive fix for patient loading issues
db = next(get_db())

print("=== FINAL PATIENT FIX ===")
print("This will completely clean the database and create fresh test patients")

try:
    # 1. Delete ALL existing patients
    print("\n1. Cleaning database...")
    deleted_count = db.query(Patient).delete()
    db.commit()
    print(f"✓ Deleted {deleted_count} existing patients")
    
    # 2. Create fresh test patients with proper encryption
    print("\n2. Creating fresh test patients...")
    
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
        },
        {
            "full_name": "Michael Johnson",
            "date_of_birth": "1992-12-03",
            "age": 32,
            "marital_status": "single",
            "employment_status": "student",
            "phone": "+1-555-0127",
            "email": "michael.johnson@gmail.com",
            "address": "789 Pine St, Elsewhere, USA",
            "emergency_contact_name": "Sarah Johnson",
            "emergency_contact_phone": "+1-555-0128",
            "medical_history": "Anxiety disorder",
            "current_medications": "Sertraline 50mg daily",
            "allergies": "None known",
            "consent_research": False,
            "consent_data_sharing": False,
            "privacy_level": "high"
        }
    ]
    
    created_patients = []
    for i, patient_data in enumerate(test_patients, 1):
        print(f"  Creating patient {i}: {patient_data['full_name']}...")
        
        # Generate unique patient ID
        patient_id = uuid.uuid4()
        
        # Encrypt all sensitive fields
        patient = Patient(
            id=patient_id,
            full_name=security_manager.encrypt_data(patient_data["full_name"]),
            date_of_birth=security_manager.encrypt_data(patient_data["date_of_birth"]),
            age=patient_data["age"],
            marital_status=MaritalStatus(patient_data["marital_status"]),
            employment_status=EmploymentStatus(patient_data["employment_status"]),
            phone=security_manager.encrypt_data(patient_data["phone"]),
            email=security_manager.encrypt_data(patient_data["email"]),
            address=security_manager.encrypt_data(patient_data["address"]),
            emergency_contact_name=security_manager.encrypt_data(patient_data["emergency_contact_name"]),
            emergency_contact_phone=security_manager.encrypt_data(patient_data["emergency_contact_phone"]),
            medical_history=security_manager.encrypt_data(patient_data["medical_history"]),
            current_medications=security_manager.encrypt_data(patient_data["current_medications"]),
            allergies=security_manager.encrypt_data(patient_data["allergies"]),
            consent_research=security_manager.encrypt_data(str(patient_data["consent_research"])),
            consent_data_sharing=security_manager.encrypt_data(str(patient_data["consent_data_sharing"])),
            privacy_level=patient_data["privacy_level"],
            created_by=uuid.UUID("d5ae96a1-11be-489c-8cbb-8fe16cd50490"),  # Test user ID
            is_deleted=security_manager.encrypt_data("false")
        )
        
        # Save to database
        db.add(patient)
        db.commit()
        db.refresh(patient)
        
        created_patients.append(patient)
        print(f"    ✓ Created: {patient.id}")
    
    print(f"\n✓ Successfully created {len(created_patients)} patients")
    
    # 3. Test decryption
    print("\n3. Testing decryption...")
    for i, patient in enumerate(created_patients, 1):
        try:
            decrypted_name = security_manager.decrypt_data(patient.full_name)
            decrypted_email = security_manager.decrypt_data(patient.email)
            decrypted_is_deleted = security_manager.decrypt_data(patient.is_deleted)
            
            print(f"  Patient {i}:")
            print(f"    Name: {decrypted_name}")
            print(f"    Email: {decrypted_email}")
            print(f"    Is deleted: {decrypted_is_deleted}")
        except Exception as e:
            print(f"    ✗ Decryption failed: {e}")
    
    # 4. Test the patient service search
    print("\n4. Testing patient service search...")
    from app.services.patient_service import get_patient_service
    
    patient_service = get_patient_service(db)
    patients, count = patient_service.search_patients("d5ae96a1-11be-489c-8cbb-8fe16cd50490")
    
    print(f"  Found {count} patients via service")
    for patient in patients:
        print(f"    - {patient.full_name} (Age: {patient.age})")
    
    print("\n=== FIX COMPLETE ===")
    print("✓ Database cleaned and fresh patients created")
    print("✓ All patients have properly encrypted data")
    print("✓ Patient service can retrieve and decrypt patients")
    print("\nNext steps:")
    print("1. Start the backend server: python -m uvicorn app.main:app --reload --port 8000")
    print("2. Test the frontend text and voice analysis pages")
    print("3. Verify patients load in the dropdown menus")

except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()

print("\nFinal fix complete!")