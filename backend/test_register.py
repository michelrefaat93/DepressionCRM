import sys
sys.path.insert(0, '.')

from app.core.database import SessionLocal
from app.services.auth_service import get_auth_service

# Create a test user
db = SessionLocal()
auth_service = get_auth_service(db)

try:
    print("Attempting to register user...")
    user = auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
        first_name="Test",
        last_name="User",
        role="doctor",
        ip_address="127.0.0.1",
        user_agent="Test Script"
    )
    print(f"Success! User created with ID: {user.id}")
    print(f"Email: {user.email}")
    print(f"Role: {user.role}")
except Exception as e:
    print(f"Error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
finally:
    db.close()
