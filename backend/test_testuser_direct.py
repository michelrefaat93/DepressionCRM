"""
Test authentication directly for testuser
"""
from app.core.database import SessionLocal
from app.services.auth_service import get_auth_service

db = SessionLocal()

try:
    auth_service = get_auth_service(db, redis_client=None)
    
    print("Testing authentication for: testuser@example.com")
    print("Password: TestPass123!")
    
    try:
        user, tokens = auth_service.authenticate_user(
            email="testuser@example.com",
            password="TestPass123!",
            ip_address="127.0.0.1",
            user_agent="test"
        )
        
        print(f"\n✅ SUCCESS!")
        print(f"User: {user.email}")
        print(f"Role: {user.role.value}")
        print(f"Tokens: {list(tokens.keys())}")
        
    except Exception as e:
        print(f"\n❌ FAILED: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        
finally:
    db.close()
