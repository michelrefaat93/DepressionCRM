"""
Test listing patients directly
"""
from app.core.database import SessionLocal
from app.services.patient_service import get_patient_service

db = SessionLocal()

try:
    patient_service = get_patient_service(db)
    
    print("Loading patients...")
    patients, total = patient_service.search_patients(
        user_id="9ca4ad8d-f064-44f5-9c09-239839c309b3",  # admin user
        search_criteria=None,
        page=1,
        page_size=10,
        decrypt_data=True  # Decrypt for display
    )
    
    print(f"✅ Patients loaded successfully!")
    print(f"Total: {total}")
    print(f"Patients: {len(patients)}")
    
    if patients:
        print(f"\nFirst patient:")
        patient = patients[0]
        print(f"  ID: {patient.id}")
        print(f"  Name: {patient.full_name}")
        print(f"  Age: {patient.age}")
    
except Exception as e:
    print(f"❌ Failed: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    
finally:
    db.close()
