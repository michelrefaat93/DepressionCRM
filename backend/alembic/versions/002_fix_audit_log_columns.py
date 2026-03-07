"""fix audit log encrypted columns

Revision ID: 002
Revises: 001
Create Date: 2026-02-28

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade():
    # Increase size of encrypted columns in audit_logs table
    op.alter_column('audit_logs', 'phi_accessed',
                    existing_type=sa.String(length=10),
                    type_=sa.String(length=255),
                    existing_nullable=True)
    
    op.alter_column('audit_logs', 'consent_verified',
                    existing_type=sa.String(length=10),
                    type_=sa.String(length=255),
                    existing_nullable=True)


def downgrade():
    # Revert to original size
    op.alter_column('audit_logs', 'phi_accessed',
                    existing_type=sa.String(length=255),
                    type_=sa.String(length=10),
                    existing_nullable=True)
    
    op.alter_column('audit_logs', 'consent_verified',
                    existing_type=sa.String(length=255),
                    type_=sa.String(length=10),
                    existing_nullable=True)
