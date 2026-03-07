"""Initial database schema for Depression Analysis CRM

Revision ID: 001
Revises: 
Create Date: 2024-01-10 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create custom enum types
    user_role_enum = postgresql.ENUM('admin', 'doctor', 'researcher', name='user_role')
    user_role_enum.create(op.get_bind())
    
    marital_status_enum = postgresql.ENUM('single', 'married', 'divorced', name='marital_status')
    marital_status_enum.create(op.get_bind())
    
    employment_status_enum = postgresql.ENUM('student', 'employee', 'unemployed', 'other', name='employment_status')
    employment_status_enum.create(op.get_bind())
    
    severity_level_enum = postgresql.ENUM('normal', 'mild', 'moderate', 'severe', name='severity_level')
    severity_level_enum.create(op.get_bind())
    
    # Create users table
    op.create_table('users',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('role', user_role_enum, nullable=False),
        sa.Column('first_name', sa.Text(), nullable=True),
        sa.Column('last_name', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('is_verified', sa.Boolean(), nullable=False),
        sa.Column('reset_token', sa.String(length=255), nullable=True),
        sa.Column('reset_token_expires', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_login', sa.DateTime(timezone=True), nullable=True),
        sa.Column('login_count', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_users_id'), 'users', ['id'], unique=False)
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    
    # Create patients table
    op.create_table('patients',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('full_name', sa.Text(), nullable=False),
        sa.Column('date_of_birth', sa.Text(), nullable=False),
        sa.Column('age', sa.Integer(), nullable=False),
        sa.Column('marital_status', marital_status_enum, nullable=False),
        sa.Column('employment_status', employment_status_enum, nullable=False),
        sa.Column('phone', sa.Text(), nullable=True),
        sa.Column('email', sa.Text(), nullable=True),
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('emergency_contact_name', sa.Text(), nullable=True),
        sa.Column('emergency_contact_phone', sa.Text(), nullable=True),
        sa.Column('medical_history', sa.Text(), nullable=True),
        sa.Column('current_medications', sa.Text(), nullable=True),
        sa.Column('allergies', sa.Text(), nullable=True),
        sa.Column('consent_research', sa.String(length=10), nullable=True),
        sa.Column('consent_data_sharing', sa.String(length=10), nullable=True),
        sa.Column('privacy_level', sa.String(length=20), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_deleted', sa.String(length=10), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_patients_id'), 'patients', ['id'], unique=False)
    
    # Create text_analyses table
    op.create_table('text_analyses',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('input_text', sa.Text(), nullable=False),
        sa.Column('word_count', sa.String(length=10), nullable=False),
        sa.Column('depression_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('severity_level', severity_level_enum, nullable=False),
        sa.Column('confidence_score', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('model_version', sa.String(length=50), nullable=False),
        sa.Column('model_architecture', sa.String(length=100), nullable=True),
        sa.Column('feature_importance', sa.Text(), nullable=True),
        sa.Column('attention_weights', sa.Text(), nullable=True),
        sa.Column('preprocessing_steps', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('inference_time_ms', sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column('text_quality_score', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('language_detected', sa.String(length=10), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_text_analyses_id'), 'text_analyses', ['id'], unique=False)
    op.create_index(op.f('ix_text_analyses_patient_id'), 'text_analyses', ['patient_id'], unique=False)
    op.create_index(op.f('ix_text_analyses_user_id'), 'text_analyses', ['user_id'], unique=False)
    op.create_index(op.f('ix_text_analyses_created_at'), 'text_analyses', ['created_at'], unique=False)
    
    # Create voice_analyses table
    op.create_table('voice_analyses',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('duration_seconds', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('sample_rate', sa.String(length=10), nullable=False),
        sa.Column('audio_format', sa.String(length=20), nullable=True),
        sa.Column('audio_features', sa.Text(), nullable=False),
        sa.Column('mfcc_features', sa.Text(), nullable=False),
        sa.Column('spectral_features', sa.Text(), nullable=True),
        sa.Column('depression_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('severity_level', severity_level_enum, nullable=False),
        sa.Column('confidence_score', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('model_version', sa.String(length=50), nullable=False),
        sa.Column('model_architecture', sa.String(length=100), nullable=True),
        sa.Column('fundamental_frequency', sa.Text(), nullable=True),
        sa.Column('speech_rate', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('pause_patterns', sa.Text(), nullable=True),
        sa.Column('spectrogram_path', sa.String(length=500), nullable=True),
        sa.Column('waveform_path', sa.String(length=500), nullable=True),
        sa.Column('preprocessing_steps', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('inference_time_ms', sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column('audio_quality_score', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('noise_level', sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_voice_analyses_id'), 'voice_analyses', ['id'], unique=False)
    op.create_index(op.f('ix_voice_analyses_patient_id'), 'voice_analyses', ['patient_id'], unique=False)
    op.create_index(op.f('ix_voice_analyses_user_id'), 'voice_analyses', ['user_id'], unique=False)
    op.create_index(op.f('ix_voice_analyses_created_at'), 'voice_analyses', ['created_at'], unique=False)
    
    # Create audit_logs table
    op.create_table('audit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('resource_type', sa.String(length=50), nullable=False),
        sa.Column('resource_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('ip_address', postgresql.INET(), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('request_method', sa.String(length=10), nullable=True),
        sa.Column('request_path', sa.String(length=500), nullable=True),
        sa.Column('status_code', sa.String(length=10), nullable=True),
        sa.Column('response_time_ms', sa.String(length=20), nullable=True),
        sa.Column('details', sa.Text(), nullable=True),
        sa.Column('session_id', sa.String(length=255), nullable=True),
        sa.Column('risk_level', sa.String(length=20), nullable=True),
        sa.Column('phi_accessed', sa.String(length=10), nullable=True),
        sa.Column('consent_verified', sa.String(length=10), nullable=True),
        sa.Column('event_signature', sa.String(length=255), nullable=False),
        sa.Column('event_hash', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_id'), 'audit_logs', ['id'], unique=False)
    op.create_index(op.f('ix_audit_logs_user_id'), 'audit_logs', ['user_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_action'), 'audit_logs', ['action'], unique=False)
    op.create_index(op.f('ix_audit_logs_resource_type'), 'audit_logs', ['resource_type'], unique=False)
    op.create_index(op.f('ix_audit_logs_resource_id'), 'audit_logs', ['resource_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_created_at'), 'audit_logs', ['created_at'], unique=False)
    
    # Create model_versions table
    op.create_table('model_versions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('model_type', sa.String(length=20), nullable=False),
        sa.Column('version', sa.String(length=50), nullable=False),
        sa.Column('model_path', sa.String(length=500), nullable=False),
        sa.Column('config_path', sa.String(length=500), nullable=True),
        sa.Column('architecture', sa.String(length=100), nullable=True),
        sa.Column('parameters_count', sa.String(length=20), nullable=True),
        sa.Column('metrics', sa.Text(), nullable=True),
        sa.Column('training_dataset', sa.String(length=200), nullable=True),
        sa.Column('training_samples', sa.String(length=20), nullable=True),
        sa.Column('training_duration', sa.String(length=20), nullable=True),
        sa.Column('is_active', sa.String(length=10), nullable=True),
        sa.Column('deployment_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('research_notes', sa.Text(), nullable=True),
        sa.Column('paper_reference', sa.String(length=500), nullable=True),
        sa.Column('validation_accuracy', sa.String(length=20), nullable=True),
        sa.Column('test_accuracy', sa.String(length=20), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_model_versions_id'), 'model_versions', ['id'], unique=False)
    op.create_index(op.f('ix_model_versions_model_type'), 'model_versions', ['model_type'], unique=False)
    op.create_index(op.f('ix_model_versions_version'), 'model_versions', ['version'], unique=False)
    op.create_index(op.f('ix_model_versions_created_at'), 'model_versions', ['created_at'], unique=False)
    
    # Create security_events table
    op.create_table('security_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('event_type', sa.String(length=50), nullable=False),
        sa.Column('severity', sa.String(length=20), nullable=False),
        sa.Column('source_ip', postgresql.INET(), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('raw_data', sa.Text(), nullable=True),
        sa.Column('detection_method', sa.String(length=100), nullable=True),
        sa.Column('confidence_score', sa.String(length=10), nullable=True),
        sa.Column('response_action', sa.String(length=100), nullable=True),
        sa.Column('response_status', sa.String(length=50), nullable=True),
        sa.Column('investigated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('investigation_notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['investigated_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_security_events_id'), 'security_events', ['id'], unique=False)
    op.create_index(op.f('ix_security_events_event_type'), 'security_events', ['event_type'], unique=False)
    op.create_index(op.f('ix_security_events_created_at'), 'security_events', ['created_at'], unique=False)


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table('security_events')
    op.drop_table('model_versions')
    op.drop_table('audit_logs')
    op.drop_table('voice_analyses')
    op.drop_table('text_analyses')
    op.drop_table('patients')
    op.drop_table('users')
    
    # Drop enum types
    op.execute('DROP TYPE IF EXISTS severity_level')
    op.execute('DROP TYPE IF EXISTS employment_status')
    op.execute('DROP TYPE IF EXISTS marital_status')
    op.execute('DROP TYPE IF EXISTS user_role')