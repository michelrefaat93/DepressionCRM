"""Create database tables for Depression Analysis CRM"""
import sys
sys.path.insert(0, '.')

from app.core.database import Base, engine
from app.models import User, Patient, TextAnalysis, VoiceAnalysis, AuditLog, ModelVersion, SecurityEvent

print("Creating all database tables...")
Base.metadata.create_all(bind=engine)
print("✓ All tables created successfully!")

# List created tables
from sqlalchemy import inspect
inspector = inspect(engine)
tables = inspector.get_table_names()
print(f"\nCreated {len(tables)} tables:")
for table in tables:
    print(f"  - {table}")
