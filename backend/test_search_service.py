from app.core.database import SessionLocal
from app.services.patient_service import get_patient_service

# Test search_patients service method
db = SessionLocal()

try:
    patient_service = get_patient_service(db)
    
    # Get admin user ID
    admin_id = "9ca4ad8d-f064-44f5-9c09-239839c309b3"
    
    print(f"Searching patients for user: {admin_id}")
    patients, total_count = patient_service.search_patients(
        user_id=admin_id,
        search_criteria=None,
        page=1,
        page_size=20,
        decrypt_data=False
    )
    
    print(f"Total count: {total_count}")
    print(f"Patients returned: {len(patients)}")
    
    for patient in patients:
        print(f"\nPatient ID: {patient.id}")
        print(f"Age: {patient.age}")
        
finally:
    db.close()
