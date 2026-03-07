#!/usr/bin/env python3
"""
Test patient persistence issue
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.patient import Patient
from app.services.patient_service import PatientService
import uuid

def test_patient_persistence():
    """Test patient creation and retrieval"""
    db = next(get_db())
    
    try:
        # Create patient service
        patient_service = PatientService(db)
        
        # Test user ID
        test_user_id = "d5ae96a1-11be-489c-8cbb-8fe16cd50490"
        
        print("=== Testing Patient Persistence ===")
        
        # 1. Create a new patient
        patient_data = {
            "full_name": "Persistence Test Patient",
            "age": 28,
            "date_of_birth": "1996-01-01",
            "marital_status": "single",
            "employment_status": "employee"
        }
        
        print("1. Creating new patient...")
        new_patient = patient_service.create_patient(
            patient_data=patient_data,
            created_by_user_id=test_user_id
        )
        print(f"   Created patient: {new_patient.id}")
        print(f"   is_deleted value: {new_patient.is_deleted}")
        
        # 2. Immediately search for patients
        print("\n2. Searching for patients immediately after creation...")
        patients, total_count = patient_service.search_patients(
            user_id=test_user_id,
            page=1,
            page_size=100
        )
        print(f"   Found {total_count} patients")
        
        # Check if our new patient is in the list
        found_patient = None
        for patient in patients:
            if str(patient.id) == str(new_patient.id):
                found_patient = patient
                break
        
        if found_patient:
            print(f"   ✅ New patient found in search results!")
            print(f"   Name: {found_patient.full_name}")
        else:
            print(f"   ❌ New patient NOT found in search results!")
            print(f"   Looking for ID: {new_patient.id}")
            print(f"   Available patient IDs: {[str(p.id) for p in patients[:5]]}")
        
        # 3. Check what encrypted values are being used
        print(f"\n3. Checking encrypted values...")
        print(f"   PatientService._encrypted_false: {patient_service._encrypted_false}")
        print(f"   New patient is_deleted: {new_patient.is_deleted}")
        print(f"   Values match: {patient_service._encrypted_false == new_patient.is_deleted}")
        
        # 4. Direct database query
        print(f"\n4. Direct database query...")
        db_patient = db.query(Patient).filter(Patient.id == new_patient.id).first()
        if db_patient:
            print(f"   ✅ Patient found in database")
            print(f"   is_deleted in DB: {db_patient.is_deleted}")
        else:
            print(f"   ❌ Patient NOT found in database")
        
        # 5. Query with the exact filter used by search_patients
        print(f"\n5. Testing search filter...")
        filtered_query = db.query(Patient).filter(
            Patient.is_deleted == patient_service._encrypted_false,
            Patient.created_by == uuid.UUID(test_user_id)
        )
        filtered_patients = filtered_query.all()
        print(f"   Patients matching filter: {len(filtered_patients)}")
        
        # Check if our patient matches the filter
        our_patient_matches = any(str(p.id) == str(new_patient.id) for p in filtered_patients)
        print(f"   Our patient matches filter: {our_patient_matches}")
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    test_patient_persistence()