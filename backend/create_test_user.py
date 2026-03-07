import sys
sys.path.insert(0, '.')

from app.core.database import SessionLocal
from app.services.auth_service import get_auth_service

# Create a test user
db = SessionLocal()
auth_service = get_auth_service(db)

email = "test@example.com"
password = "TestPassword123!"

try:
    print(f"Creating test user: {email}")
    print(f"Password: {password}")
    
    user = auth_service.register_user(
        email=email,
        password=password,
        first_name="Test",
        last_name="User",
        role="doctor",
        ip_address="127.0.0.1",
        user_agent="Test Script"
    )
    print(f"\n✓ Success! User created:")
    print(f"  Email: {user.email}")
    print(f"  Role: {user.role}")
    print(f"  ID: {user.id}")
    print(f"\nYou can now login with:")
    print(f"  Email: {email}")
    print(f"  Password: {password}")
except Exception as e:
    print(f"\n✗ Error: {type(e).__name__}: {e}")
finally:
    db.close()
