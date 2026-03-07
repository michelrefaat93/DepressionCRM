"""
Verify password directly
"""
from app.core.database import SessionLocal
from app.models.user import User
from app.core.security import security_manager

db = SessionLocal()

try:
    user = db.query(User).filter(User.email == "testuser@example.com").first()
    
    if user:
        print(f"User found: {user.email}")
        print(f"Password hash: {user.password_hash[:50]}...")
        
        # Test password
        password = "TestPass123!"
        is_valid = security_manager.verify_password(password, user.password_hash)
        
        print(f"\nTesting password: {password}")
        print(f"Result: {'✅ VALID' if is_valid else '❌ INVALID'}")
        
        # Try hashing the password and comparing
        new_hash = security_manager.hash_password(password)
        print(f"\nNew hash would be: {new_hash[:50]}...")
        
    else:
        print("User not found")
        
finally:
    db.close()
