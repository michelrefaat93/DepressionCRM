"""
Create a completely fresh user for testing
"""
from app.core.database import SessionLocal
from app.models.user import User, UserRole
from app.core.security import security_manager
from datetime import datetime
import uuid

db = SessionLocal()

try:
    # Delete old test user if exists
    old_user = db.query(User).filter(User.email == "admin@test.com").first()
    if old_user:
        db.delete(old_user)
        db.commit()
        print("Deleted old admin@test.com user")
    
    # Create fresh user with simple password
    email = "admin@test.com"
    password = "Admin123!"
    
    # Hash password
    password_hash = security_manager.hash_password(password)
    
    # Encrypt names
    first_name = security_manager.encrypt_data("Admin")
    last_name = security_manager.encrypt_data("User")
    
    # Create user
    new_user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=password_hash,
        first_name=first_name,
        last_name=last_name,
        role=UserRole.ADMIN,
        is_active=True,
        email_verified=True,
        created_at=datetime.utcnow()
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    print("✅ Fresh user created successfully!")
    print(f"   Email: {email}")
    print(f"   Password: {password}")
    print(f"   Role: ADMIN")
    print(f"   ID: {new_user.id}")
    
    # Verify password works
    is_valid = security_manager.verify_password(password, new_user.password_hash)
    print(f"\n✅ Password verification: {'PASSED' if is_valid else 'FAILED'}")
    
except Exception as e:
    print(f"❌ Error: {e}")
    db.rollback()
finally:
    db.close()
