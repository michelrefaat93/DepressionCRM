"""
Reset testuser password to TestPass123!
"""
from app.core.database import SessionLocal
from app.models.user import User
from app.core.security import security_manager

db = SessionLocal()

try:
    # Find testuser
    user = db.query(User).filter(User.email == "testuser@example.com").first()
    
    if user:
        # Hash new password
        new_password = "TestPass123!"
        user.password_hash = security_manager.hash_password(new_password)
        db.commit()
        print(f"✅ Password reset for {user.email}")
        print(f"   New password: {new_password}")
    else:
        print("❌ User not found")
        
finally:
    db.close()
