"""
Test patient creation directly
"""
from app.core.database import SessionLocal
from app.services.patient_service import get_patient_service

db = SessionLocal()

try:
    patient_service = get_patient_service(db)
    
    patient_data = {
        "full_name": "Test Patient",
        "date_of_birth": "1990-01-01",
        "age": 34,
        "marital_status": "single",
        "employment_status": "employee",
        "email": "testpatient@gmail.com",
        "phone": "555-0123",
        "address": "123 Test St",
        "emergency_contact_name": "Emergency Contact",
        "emergency_contact_phone": "555-0124",
        "medical_history": "No known conditions",
        "current_medications": "None",
        "allergies": "None"
    }
    
    print("Creating patient...")
    patient = patient_service.create_patient(
        patient_data=patient_data,
        created_by_user_id="9ca4ad8d-f064-44f5-9c09-239839c309b3",  # admin user
        ip_address="127.0.0.1",
        user_agent="test"
    )
    
    print(f"✅ Patient created successfully!")
    print(f"ID: {patient.id}")
    print(f"Name: {patient.full_name}")
    
except Exception as e:
    print(f"❌ Failed: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    
finally:
    db.close()
