#!/usr/bin/env python3

import sys
sys.path.append('.')

from app.core.database import get_db
from app.services.patient_service import get_patient_service
from app.core.security import security_manager
from app.models.patient import Patient

# Clean up corrupted patient data
db = next(get_db())

print("Cleaning up corrupted patient data...")

try:
    # Delete all existing patients to start fresh
    deleted_count = db.query(Patient).delete()
    db.commit()
    print(f"✓ Deleted {deleted_count} existing patients")
    
    # Create fresh test patients with proper encryption
    patient_service = get_patient_service(db)
    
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
    for patient_data in test_patients:
        print(f"Creating patient: {patient_data['full_name']}...")
        patient = patient_service.create_patient(
            patient_data=patient_data,
            created_by_user_id="d5ae96a1-11be-489c-8cbb-8fe16cd50490",  # Test user ID
            ip_address="127.0.0.1",
            user_agent="Test Script"
        )
        created_patients.append(patient)
        print(f"✓ Created patient: {patient.id}")
    
    # Test retrieval and decryption
    print("\nTesting patient retrieval and decryption...")
    for patient in created_patients:
        retrieved_patient = patient_service.get_patient_by_id(
            patient_id=str(patient.id),
            user_id="d5ae96a1-11be-489c-8cbb-8fe16cd50490",
            decrypt_data=True
        )
        
        if retrieved_patient:
            print(f"✓ Retrieved and decrypted: {retrieved_patient.full_name}")
            print(f"  Age: {retrieved_patient.age}")
            print(f"  Email: {retrieved_patient.email}")
            print(f"  Research consent: {retrieved_patient.consent_research}")
        else:
            print(f"✗ Failed to retrieve patient: {patient.id}")
    
    # Test search functionality
    print("\nTesting patient search...")
    patients, count = patient_service.search_patients("d5ae96a1-11be-489c-8cbb-8fe16cd50490")
    print(f"✓ Found {count} patients in search")
    
    if patients:
        for p in patients:
            print(f"  - {p.full_name} (Age: {p.age}, Email: {p.email})")
    
    print(f"\n✓ Successfully created {len(created_patients)} test patients with proper encryption!")

except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()

print("\nPatient data cleanup and setup complete!")