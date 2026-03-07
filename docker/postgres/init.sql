-- Initialize Depression Analysis CRM Database
-- This script sets up the initial database configuration

-- Create database if it doesn't exist
-- (This is handled by the POSTGRES_DB environment variable in Docker)

-- Enable UUID extension for generating UUIDs
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable pgcrypto extension for encryption functions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create custom types for enums
DO $$ BEGIN
    CREATE TYPE user_role AS ENUM ('admin', 'doctor', 'researcher');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE marital_status AS ENUM ('single', 'married', 'divorced');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE employment_status AS ENUM ('student', 'employee', 'unemployed', 'other');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE severity_level AS ENUM ('normal', 'mild', 'moderate', 'severe');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE model_type AS ENUM ('text', 'voice');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Create indexes for better performance (will be created by SQLAlchemy models)
-- These are just placeholders for reference

-- Set default timezone
SET timezone = 'UTC';

-- Create a function for updating timestamps
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Log initialization
INSERT INTO pg_stat_statements_reset() ON CONFLICT DO NOTHING;

-- Database initialization complete
SELECT 'Depression Analysis CRM database initialized successfully' as status;