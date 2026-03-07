#!/usr/bin/env python3
"""
Simple test to verify authentication functionality works.
"""

import os
import sys

# Set environment variables before importing anything
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test_secret_key_must_be_at_least_32_characters_long_for_testing"
os.environ["ENCRYPTION_KEY"] = "test_encryption_key_must_be_at_least_32_characters_long_for_testing"
os.environ["ENVIRONMENT"] = "test"
os.environ["TESTING"] = "true"
os.environ["DEBUG"] = "true"

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.services.auth_service import get_auth_service
from app.models.user import UserRole
from tests.mock_redis import mock_redis

def test_auth_simple():
    """Simple authentication test."""
    print("Setting up test database...")
    
    # Create in-memory SQLite database
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    
    # Create session
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    
    try:
        print("Creating auth service...")
        auth_service = get_auth_service(session, mock_redis)
        
        print("Registering user...")
        user = auth_service.register_user(
            email="test@example.com",
            password="SecurePass123!",
            first_name="John",
            last_name="Doe",
            role=UserRole.DOCTOR
        )
        
        print(f"User registered: {user.email}")
        
        print("Authenticating user...")
        user, tokens = auth_service.authenticate_user(
            email="test@example.com",
            password="SecurePass123!"
        )
        
        print(f"Authentication successful: {user.email}")
        print(f"Access token: {tokens['access_token'][:50]}...")
        
        print("✅ All tests passed!")
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        session.close()
    
    return True

if __name__ == "__main__":
    success = test_auth_simple()
    sys.exit(0 if success else 1)