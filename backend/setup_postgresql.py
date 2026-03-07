"""
PostgreSQL Database Setup Script for Depression Analysis CRM

This script creates all necessary tables and initial data in PostgreSQL.
"""

import sys
import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import structlog

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.security import security_manager
from app.models.user import User, UserRole
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.analysis import TextAnalysis, VoiceAnalysis
from app.models.audit import AuditLog
from app.core.database import Base

logger = structlog.get_logger()


def create_postgresql_database(db_url: str):
    """Create the PostgreSQL database if it doesn't exist."""
    # Extract database name from URL
    # Format: postgresql://user:password@host:port/dbname
    parts = db_url.split('/')
    db_name = parts[-1].split('?')[0]  # Remove query parameters if any
    base_url = '/'.join(parts[:-1]) + '/postgres'  # Connect to default postgres db
    
    try:
        # Connect to default postgres database
        engine = create_engine(base_url, isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            # Check if database exists
            result = conn.execute(
                text(f"SELECT 1 FROM pg_database WHERE datname = '{db_name}'")
            )
            exists = result.scalar()
            
            if not exists:
                # Create database
                conn.execute(text(f"CREATE DATABASE {db_name}"))
                print(f"✅ Created database: {db_name}")
            else:
                print(f"✅ Database already exists: {db_name}")
        
        engine.dispose()
        return True
        
    except Exception as e:
        print(f"❌ Error creating database: {e}")
        return False


def create_tables(db_url: str):
    """Create all tables in the database."""
    try:
        engine = create_engine(db_url)
        
        # Create all tables
        Base.metadata.create_all(bind=engine)
        
        print("✅ All tables created successfully")
        print("\nTables created:")
        print("  - users")
        print("  - patients")
        print("  - text_analyses")
        print("  - voice_analyses")
        print("  - audit_logs")
        
        engine.dispose()
        return True
        
    except Exception as e:
        print(f"❌ Error creating tables: {e}")
        import traceback
        traceback.print_exc()
        return False


def create_test_user(db_url: str):
    """Create a test user for development."""
    try:
        engine = create_engine(db_url)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        
        # Check if user already exists
        existing_user = db.query(User).filter(User.email == "testuser@example.com").first()
        
        if existing_user:
            print("✅ Test user already exists: testuser@example.com")
            db.close()
            engine.dispose()
            return True
        
        # Create test user
        import uuid
        from datetime import datetime
        
        user = User(
            id=uuid.uuid4(),
            email="testuser@example.com",
            password_hash=security_manager.hash_password("TestPass123!"),
            role=UserRole.DOCTOR,
            first_name="Test",
            last_name="User",
            is_active=True,
            email_verified=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        db.add(user)
        db.commit()
        
        print("✅ Test user created:")
        print(f"   Email: testuser@example.com")
        print(f"   Password: TestPass123!")
        print(f"   Role: doctor")
        print(f"   ID: {user.id}")
        
        db.close()
        engine.dispose()
        return True
        
    except Exception as e:
        print(f"❌ Error creating test user: {e}")
        import traceback
        traceback.print_exc()
        return False


def create_test_patients(db_url: str):
    """Create test patients."""
    try:
        engine = create_engine(db_url)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        
        # Get test user
        test_user = db.query(User).filter(User.email == "testuser@example.com").first()
        if not test_user:
            print("❌ Test user not found. Create user first.")
            return False
        
        # Check if patients already exist
        existing_count = db.query(Patient).count()
        if existing_count > 0:
            print(f"✅ Database already has {existing_count} patients")
            db.close()
            engine.dispose()
            return True
        
        # Create test patients
        import uuid
        from datetime import datetime
        
        patients_data = [
            {
                "full_name": "John Doe",
                "date_of_birth": "1992-05-15",
                "age": 34,
                "marital_status": "single",
                "employment_status": "employee",
                "email": "john.doe@example.com",
                "phone": "+1-555-0101"
            },
            {
                "full_name": "Jane Smith",
                "date_of_birth": "1987-08-22",
                "age": 39,
                "marital_status": "married",
                "employment_status": "employee",
                "email": "jane.smith@example.com",
                "phone": "+1-555-0102"
            },
            {
                "full_name": "Bob Johnson",
                "date_of_birth": "1994-03-10",
                "age": 32,
                "marital_status": "single",
                "employment_status": "student",
                "email": "bob.johnson@example.com",
                "phone": "+1-555-0103"
            },
            {
                "full_name": "Alice Williams",
                "date_of_birth": "1980-11-30",
                "age": 46,
                "marital_status": "divorced",
                "employment_status": "employee",
                "email": "alice.williams@example.com",
                "phone": "+1-555-0104"
            }
        ]
        
        print("\n✅ Creating test patients...")
        
        for patient_data in patients_data:
            # Encrypt sensitive fields
            encrypted_name = security_manager.encrypt_data(patient_data["full_name"])
            encrypted_dob = security_manager.encrypt_data(patient_data["date_of_birth"])
            encrypted_email = security_manager.encrypt_data(patient_data["email"])
            encrypted_phone = security_manager.encrypt_data(patient_data["phone"])
            
            # Create patient
            patient = Patient(
                id=uuid.uuid4(),
                full_name=encrypted_name,
                date_of_birth=encrypted_dob,
                age=patient_data["age"],
                marital_status=MaritalStatus(patient_data["marital_status"]),
                employment_status=EmploymentStatus(patient_data["employment_status"]),
                email=encrypted_email,
                phone=encrypted_phone,
                consent_research=security_manager.encrypt_data("false"),
                consent_data_sharing=security_manager.encrypt_data("false"),
                privacy_level="standard",
                created_by=test_user.id,
                is_deleted=security_manager.encrypt_data("false"),
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            db.add(patient)
            print(f"   - {patient_data['full_name']} (Age: {patient_data['age']})")
        
        db.commit()
        print(f"\n✅ Created {len(patients_data)} test patients")
        
        db.close()
        engine.dispose()
        return True
        
    except Exception as e:
        print(f"❌ Error creating test patients: {e}")
        import traceback
        traceback.print_exc()
        return False


def verify_setup(db_url: str):
    """Verify the database setup."""
    try:
        engine = create_engine(db_url)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        
        print("\n" + "="*80)
        print("DATABASE VERIFICATION")
        print("="*80)
        
        # Check users
        user_count = db.query(User).count()
        print(f"\n✅ Users: {user_count}")
        
        # Check patients
        patient_count = db.query(Patient).count()
        print(f"✅ Patients: {patient_count}")
        
        # Check analyses
        text_analysis_count = db.query(TextAnalysis).count()
        voice_analysis_count = db.query(VoiceAnalysis).count()
        print(f"✅ Text Analyses: {text_analysis_count}")
        print(f"✅ Voice Analyses: {voice_analysis_count}")
        
        # Check audit logs
        audit_count = db.query(AuditLog).count()
        print(f"✅ Audit Logs: {audit_count}")
        
        print("\n" + "="*80)
        print("SETUP COMPLETE!")
        print("="*80)
        print("\nYou can now:")
        print("1. Start the backend: python -m uvicorn app.main:app --reload")
        print("2. Login with: testuser@example.com / TestPass123!")
        print("3. Access the API at: http://localhost:8000")
        print("4. View API docs at: http://localhost:8000/docs")
        
        db.close()
        engine.dispose()
        return True
        
    except Exception as e:
        print(f"❌ Error verifying setup: {e}")
        return False


def main():
    """Main setup function."""
    print("="*80)
    print("POSTGRESQL DATABASE SETUP FOR DEPRESSION ANALYSIS CRM")
    print("="*80)
    
    # Get database URL from environment or use default
    db_url = os.getenv(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/depression_crm"
    )
    
    print(f"\nDatabase URL: {db_url.split('@')[1] if '@' in db_url else db_url}")
    print("\nStarting setup...\n")
    
    # Step 1: Create database
    print("Step 1: Creating database...")
    if not create_postgresql_database(db_url):
        print("\n❌ Setup failed at database creation")
        return False
    
    # Step 2: Create tables
    print("\nStep 2: Creating tables...")
    if not create_tables(db_url):
        print("\n❌ Setup failed at table creation")
        return False
    
    # Step 3: Create test user
    print("\nStep 3: Creating test user...")
    if not create_test_user(db_url):
        print("\n❌ Setup failed at user creation")
        return False
    
    # Step 4: Create test patients
    print("\nStep 4: Creating test patients...")
    if not create_test_patients(db_url):
        print("\n❌ Setup failed at patient creation")
        return False
    
    # Step 5: Verify setup
    if not verify_setup(db_url):
        print("\n❌ Setup verification failed")
        return False
    
    return True


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n❌ Setup cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Setup failed with error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
