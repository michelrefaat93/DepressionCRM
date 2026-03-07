#!/usr/bin/env python3

import sys
sys.path.insert(0, '.')

from app.core.database import SessionLocal
from app.services.patient_service import get_patient_service
from app.services.database_service import get_database_service
from app.services.audit_service import get_audit_service
from app.models.patient import Patient
import uuid

# Create database session
db = SessionLocal()

try:
    # Get services
    audit_service = get_audit_service(db)
    db_service = get_database_service(db, audit_service)
    patient_service = get_patient_service(db)
    
    # Test user ID formats
    user_id_with_hyphens = "d5ae96a1-11be-489c-8cbb-8fe16cd50490"
    user_id_without_hyphens = "d5ae96a111be489c8cbb8fe16cd50490"
    
    print(f"User ID with hyphens: {user_id_with_hyphens}")
    print(f"User ID without hyphens: {user_id_without_hyphens}")
    
    # Convert to UUID objects
    uuid_with_hyphens = uuid.UUID(user_id_with_hyphens)
    uuid_without_hyphens = uuid.UUID(user_id_without_hyphens)
    
    print(f"\nUUID object from with hyphens: {uuid_with_hyphens}")
    print(f"UUID object from without hyphens: {uuid_without_hyphens}")
    print(f"Are they equal? {uuid_with_hyphens == uuid_without_hyphens}")
    
    # Check what's actually in the database
    print("\n=== Database Query Tests ===")
    
    # Query 1: Direct query with UUID object (with hyphens)
    patients_1 = db.query(Patient).filter(Patient.created_by == uuid_with_hyphens).all()
    print(f"Patients found with UUID(with_hyphens): {len(patients_1)}")
    
    # Query 2: Direct query with UUID object (without hyphens)  
    patients_2 = db.query(Patient).filter(Patient.created_by == uuid_without_hyphens).all()
    print(f"Patients found with UUID(without_hyphens): {len(patients_2)}")
    
    # Query 3: Check what the actual created_by values look like
    all_patients = db.query(Patient).limit(5).all()
    print(f"\nFirst 5 patients' created_by values:")
    for i, patient in enumerate(all_patients):
        print(f"  Patient {i+1}: created_by = {patient.created_by} (type: {type(patient.created_by)})")
    
    # Query 4: Test the patient service search method
    print(f"\n=== Patient Service Search Tests ===")
    patients_service_1, count_1 = patient_service.search_patients(user_id_with_hyphens)
    print(f"Patient service search with hyphens: {len(patients_service_1)} patients, total count: {count_1}")
    
    patients_service_2, count_2 = patient_service.search_patients(user_id_without_hyphens)
    print(f"Patient service search without hyphens: {len(patients_service_2)} patients, total count: {count_2}")
    
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()