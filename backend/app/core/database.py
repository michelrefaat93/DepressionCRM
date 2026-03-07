"""
Database configuration and management for Depression Analysis CRM.

This module handles database connections, session management, and provides
encrypted storage capabilities for HIPAA compliance.
"""

from sqlalchemy import create_engine, MetaData, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
import structlog
from typing import Generator
import asyncio

from app.core.config import settings

logger = structlog.get_logger()

# Create SQLAlchemy engine with connection pooling
database_url = settings.DATABASE_URL
if "sqlite" in database_url:
    # SQLite-specific configuration
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=settings.DEBUG,  # Log SQL queries in debug mode
    )
else:
    # PostgreSQL and other databases
    engine = create_engine(
        database_url,
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=settings.DATABASE_MAX_OVERFLOW,
        pool_timeout=settings.DATABASE_POOL_TIMEOUT,
        pool_pre_ping=True,  # Verify connections before use
        echo=settings.DEBUG,  # Log SQL queries in debug mode
    )

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create declarative base for models
Base = declarative_base()

# Metadata for database schema
metadata = MetaData()


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Set SQLite pragmas for better performance and security."""
    if "sqlite" in settings.DATABASE_URL:
        cursor = dbapi_connection.cursor()
        # Enable foreign key constraints
        cursor.execute("PRAGMA foreign_keys=ON")
        # Enable WAL mode for better concurrency
        cursor.execute("PRAGMA journal_mode=WAL")
        # Set secure delete mode
        cursor.execute("PRAGMA secure_delete=ON")
        cursor.close()


def get_db() -> Generator[Session, None, None]:
    """
    Dependency to get database session.
    
    Yields:
        Session: SQLAlchemy database session
    """
    db = SessionLocal()
    try:
        yield db
    except Exception as e:
        logger.error("Database session error", exc_info=e)
        db.rollback()
        raise
    finally:
        db.close()


async def init_db() -> None:
    """Initialize database tables and perform startup checks."""
    try:
        # Import all models to ensure they are registered
        from app.models import (
            User, Patient, TextAnalysis, VoiceAnalysis, 
            AuditLog, ModelVersion, SecurityEvent
        )
        
        # Create all tables (in production, use Alembic migrations)
        if settings.DEBUG:
            Base.metadata.create_all(bind=engine)
            logger.info("Database tables created successfully (DEBUG mode)")
        
        # Perform database health check
        from sqlalchemy import text
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            logger.info("Database connection verified")
            
    except Exception as e:
        logger.error("Database initialization failed", exc_info=e)
        raise


class DatabaseManager:
    """Database manager for advanced operations and monitoring."""
    
    def __init__(self):
        self.engine = engine
        self.session_factory = SessionLocal
    
    def get_session(self) -> Session:
        """Get a new database session."""
        return self.session_factory()
    
    def health_check(self) -> dict:
        """Perform database health check."""
        try:
            with self.get_session() as db:
                result = db.execute("SELECT 1").scalar()
                
                # Get connection pool status
                pool = self.engine.pool
                pool_status = {
                    "size": pool.size(),
                    "checked_in": pool.checkedin(),
                    "checked_out": pool.checkedout(),
                    "overflow": pool.overflow(),
                    "invalid": pool.invalid()
                }
                
                return {
                    "status": "healthy",
                    "connection_test": result == 1,
                    "pool_status": pool_status
                }
                
        except Exception as e:
            logger.error("Database health check failed", exc_info=e)
            return {
                "status": "unhealthy",
                "error": str(e)
            }
    
    def get_connection_info(self) -> dict:
        """Get database connection information."""
        return {
            "url": settings.DATABASE_URL.split("@")[-1] if "@" in settings.DATABASE_URL else "hidden",
            "pool_size": settings.DATABASE_POOL_SIZE,
            "max_overflow": settings.DATABASE_MAX_OVERFLOW,
            "timeout": settings.DATABASE_POOL_TIMEOUT
        }
    
    async def backup_database(self, backup_path: str) -> bool:
        """Create database backup (implementation depends on database type)."""
        try:
            # This is a placeholder - actual implementation would depend on database type
            logger.info(f"Database backup initiated to {backup_path}")
            
            # For PostgreSQL, you would use pg_dump
            # For SQLite, you would copy the file
            # Implementation would go here
            
            return True
            
        except Exception as e:
            logger.error("Database backup failed", exc_info=e)
            return False
    
    def execute_maintenance(self) -> dict:
        """Execute database maintenance tasks."""
        try:
            maintenance_results = {}
            
            with self.get_session() as db:
                # Analyze tables for query optimization
                if "postgresql" in settings.DATABASE_URL:
                    db.execute("ANALYZE")
                    maintenance_results["analyze"] = "completed"
                
                # Vacuum for space reclamation (PostgreSQL/SQLite)
                if "sqlite" in settings.DATABASE_URL:
                    db.execute("VACUUM")
                    maintenance_results["vacuum"] = "completed"
                
                db.commit()
            
            logger.info("Database maintenance completed", results=maintenance_results)
            return maintenance_results
            
        except Exception as e:
            logger.error("Database maintenance failed", exc_info=e)
            return {"error": str(e)}


# Global database manager instance
db_manager = DatabaseManager()


# Database utilities for encrypted fields
class EncryptedField:
    """Utility class for handling encrypted database fields."""
    
    def __init__(self, security_manager):
        self.security_manager = security_manager
    
    def encrypt_value(self, value: str) -> str:
        """Encrypt a value for database storage."""
        if value is None:
            return None
        return self.security_manager.encrypt_data(value)
    
    def decrypt_value(self, encrypted_value: str) -> str:
        """Decrypt a value from database storage."""
        if encrypted_value is None:
            return None
        return self.security_manager.decrypt_data(encrypted_value)


# Transaction management utilities
class TransactionManager:
    """Context manager for database transactions with proper error handling."""
    
    def __init__(self, db: Session):
        self.db = db
        self.committed = False
    
    def __enter__(self):
        return self.db
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None and not self.committed:
            try:
                self.db.commit()
                self.committed = True
            except Exception as e:
                logger.error("Transaction commit failed", exc_info=e)
                self.db.rollback()
                raise
        elif exc_type is not None:
            logger.error("Transaction failed, rolling back", exc_info=exc_val)
            self.db.rollback()
    
    def commit(self):
        """Manually commit the transaction."""
        if not self.committed:
            self.db.commit()
            self.committed = True
    
    def rollback(self):
        """Manually rollback the transaction."""
        self.db.rollback()


def get_transaction(db: Session) -> TransactionManager:
    """Get a transaction manager for the given session."""
    return TransactionManager(db)