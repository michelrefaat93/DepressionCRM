from app.core.database import SessionLocal
from app.models.patient import Patient
from app.core.security import security_manager

# Check patients in database
db = SessionLocal()

try:
    patients = db.query(Patient).all()
    print(f"Total patients in database: {len(patients)}")
    
    for patient in patients:
        print(f"\nPatient ID: {patient.id}")
        print(f"Created by: {patient.created_by}")
        print(f"Age: {patient.age}")
        
        # Check is_deleted field
        try:
            is_deleted = security_manager.decrypt_data(patient.is_deleted)
            print(f"Is deleted: {is_deleted}")
        except Exception as e:
            print(f"Error decrypting is_deleted: {e}")
        
        # Check full_name
        try:
            full_name = security_manager.decrypt_data(patient.full_name)
            print(f"Full name: {full_name}")
        except Exception as e:
            print(f"Error decrypting full_name: {e}")
            
finally:
    db.close()
