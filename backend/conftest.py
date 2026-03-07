"""
Global pytest configuration for the Depression Analysis CRM backend.

This module sets up test environment configuration and fixtures
that are shared across all test modules.
"""

import os
import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from unittest.mock import patch

# Set test environment variables first
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test_secret_key_must_be_at_least_32_characters_long_for_testing"
os.environ["ENCRYPTION_KEY"] = "test_encryption_key_must_be_at_least_32_characters_long_for_testing"
os.environ["ENVIRONMENT"] = "test"
os.environ["TESTING"] = "true"
os.environ["DEBUG"] = "true"

# Import after setting environment variables
from app.core.database import Base
from app.models import (
    User, Patient, TextAnalysis, VoiceAnalysis, 
    AuditLog, ModelVersion, SecurityEvent
)
from tests.mock_redis import mock_redis


def pytest_configure(config):
    """Configure pytest with test environment settings."""
    # Load test environment variables
    test_env_path = os.path.join(os.path.dirname(__file__), '.env.test')
    if os.path.exists(test_env_path):
        load_dotenv(test_env_path, override=True)
    
    # Set test environment
    os.environ['ENVIRONMENT'] = 'test'


@pytest.fixture(scope="function")
def test_engine():
    """Create test database engine."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False}
    )
    # Create all tables for this test
    Base.metadata.create_all(bind=engine)
    yield engine
    # Drop all tables after this test
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(scope="function")
def test_session_factory(test_engine):
    """Create test session factory."""
    return sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="function", autouse=False)
def setup_test_database(test_engine):
    """Set up test database with all tables."""
    # Tables are already created in test_engine fixture
    yield
    # Tables are already dropped in test_engine fixture


@pytest.fixture(scope="session", autouse=True)
def mock_redis_fixture():
    """Mock Redis for all tests."""
    with patch('redis.Redis') as mock_redis_class:
        mock_redis_class.return_value = mock_redis
        # Also patch redis.from_url
        with patch('redis.from_url') as mock_from_url:
            mock_from_url.return_value = mock_redis
            yield mock_redis


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """Set up test environment before running tests."""
    # Ensure test environment variables are loaded
    test_env_path = os.path.join(os.path.dirname(__file__), '.env.test')
    if os.path.exists(test_env_path):
        load_dotenv(test_env_path, override=True)
    
    # Set test-specific environment variables
    os.environ['ENVIRONMENT'] = 'test'
    os.environ['DEBUG'] = 'true'
    
    yield
    
    # Cleanup after tests
    pass


@pytest.fixture
def db_session(test_session_factory, test_engine, mock_redis_fixture):
    """Create test database session with proper cleanup."""
    session = test_session_factory()
    
    # Clear mock Redis before each test
    mock_redis_fixture.flushall()
    
    try:
        yield session
    finally:
        # Clean up all data after each test
        session.rollback()
        # Clear all tables in reverse order to handle foreign keys
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(table.delete())
        session.commit()
        session.close()
        
        # Clear mock Redis after each test
        mock_redis_fixture.flushall()