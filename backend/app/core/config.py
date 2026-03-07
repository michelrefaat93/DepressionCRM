"""
Configuration settings for the Depression Analysis CRM system.

This module handles all configuration settings including database connections,
security settings, AI model configurations, and environment-specific settings.
All sensitive information is loaded from environment variables.
"""

from pydantic_settings import BaseSettings
from pydantic import Field, field_validator
from typing import List, Optional, Union
import os
from pathlib import Path


class Settings(BaseSettings):
    """Application settings with validation and environment variable support."""
    
    # Application Settings
    APP_NAME: str = "Depression Analysis CRM"
    DEBUG: bool = Field(default=False, env="DEBUG")
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = Field(default="production", env="ENVIRONMENT")
    TESTING: bool = Field(default=False, env="TESTING")
    
    # Security Settings
    SECRET_KEY: str = Field(..., env="SECRET_KEY")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # Password Security
    PASSWORD_MIN_LENGTH: int = 8
    PASSWORD_REQUIRE_UPPERCASE: bool = True
    PASSWORD_REQUIRE_LOWERCASE: bool = True
    PASSWORD_REQUIRE_NUMBERS: bool = True
    PASSWORD_REQUIRE_SPECIAL: bool = True
    
    # Database Settings
    DATABASE_URL: str = Field(..., env="DATABASE_URL")
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_TIMEOUT: int = 30
    
    # Redis Settings
    REDIS_URL: str = Field(default="redis://localhost:6379", env="REDIS_URL")
    REDIS_HOST: str = Field(default="localhost", env="REDIS_HOST")
    REDIS_PORT: int = Field(default=6379, env="REDIS_PORT")
    REDIS_PASSWORD: Optional[str] = Field(default=None, env="REDIS_PASSWORD")
    
    # Encryption Settings
    ENCRYPTION_KEY: str = Field(..., env="ENCRYPTION_KEY")
    
    # CORS Settings
    ALLOWED_ORIGINS: Union[List[str], str] = Field(
        default=["http://localhost:3000", "https://localhost:3000"],
        env="ALLOWED_ORIGINS"
    )
    ALLOWED_HOSTS: Union[List[str], str] = Field(
        default=["localhost", "127.0.0.1"],
        env="ALLOWED_HOSTS"
    )
    
    # AI Model Settings
    MODEL_PATH: str = Field(default="./models", env="MODEL_PATH")
    TEXT_MODEL_NAME: str = "text_depression_cnn_lstm"
    VOICE_MODEL_NAME: str = "voice_depression_cnn_lstm"
    
    # Text Analysis Settings
    MIN_TEXT_WORDS: int = 20
    MAX_TEXT_WORDS: int = 150
    VOCABULARY_SIZE: int = 20000
    EMBEDDING_DIM: int = 300
    MAX_SEQUENCE_LENGTH: int = 200
    
    # Voice Analysis Settings
    SAMPLE_RATE: int = 16000
    MIN_AUDIO_DURATION: float = 5.0  # seconds
    MAX_AUDIO_DURATION: float = 30.0  # seconds
    MFCC_FEATURES: int = 13
    
    # Performance Settings
    TEXT_INFERENCE_TIMEOUT: int = 5  # seconds
    VOICE_INFERENCE_TIMEOUT: int = 10  # seconds
    MAX_BATCH_SIZE: int = 32
    
    # GPU Settings
    USE_GPU: bool = Field(default=True, env="USE_GPU")
    GPU_MEMORY_FRACTION: float = 0.8
    
    # Rate Limiting and Session Management
    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_BURST: int = 10
    MAX_LOGIN_ATTEMPTS: int = 5
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    ACCOUNT_LOCKOUT_MINUTES: int = 30
    SESSION_TIMEOUT_MINUTES: int = 30
    RATE_LIMIT_WINDOW_MINUTES: int = 15
    MAX_REQUESTS_PER_WINDOW: int = 100
    MAX_CONCURRENT_SESSIONS_PER_USER: int = 3
    
    # File Upload Settings
    MAX_UPLOAD_SIZE: int = 50 * 1024 * 1024  # 50MB
    ALLOWED_AUDIO_FORMATS: List[str] = ["wav", "mp3", "m4a", "flac"]
    
    # Logging Settings
    LOG_LEVEL: str = Field(default="INFO", env="LOG_LEVEL")
    LOG_FORMAT: str = "json"
    
    # Email Settings (for password reset)
    SMTP_HOST: Optional[str] = Field(default=None, env="SMTP_HOST")
    SMTP_PORT: int = Field(default=587, env="SMTP_PORT")
    SMTP_USERNAME: Optional[str] = Field(default=None, env="SMTP_USERNAME")
    SMTP_PASSWORD: Optional[str] = Field(default=None, env="SMTP_PASSWORD")
    SMTP_USE_TLS: bool = Field(default=True, env="SMTP_USE_TLS")
    
    # Medical Compliance Settings
    HIPAA_COMPLIANT: bool = True
    GDPR_COMPLIANT: bool = True
    AUDIT_LOG_RETENTION_DAYS: int = 2555  # 7 years
    
    # Report Settings
    REPORTS_PATH: str = Field(default="./reports", env="REPORTS_PATH")
    MAX_REPORT_SIZE: int = 100 * 1024 * 1024  # 100MB
    
    # Backup Settings
    BACKUP_PATH: str = Field(default="./backups", env="BACKUP_PATH")
    BACKUP_RETENTION_DAYS: int = 90
    
    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        """Parse CORS origins from string or list."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v
    
    @field_validator("ALLOWED_HOSTS", mode="before")
    @classmethod
    def parse_allowed_hosts(cls, v):
        """Parse allowed hosts from string or list."""
        if isinstance(v, str):
            return [host.strip() for host in v.split(",")]
        return v
    
    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v):
        """Validate secret key strength."""
        if len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return v
    
    @field_validator("ENCRYPTION_KEY")
    @classmethod
    def validate_encryption_key(cls, v):
        """Validate encryption key format."""
        if len(v) < 32:
            raise ValueError("ENCRYPTION_KEY must be at least 32 characters long")
        return v
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


# Create settings instance
settings = Settings()

# Create necessary directories
Path(settings.MODEL_PATH).mkdir(parents=True, exist_ok=True)
Path(settings.REPORTS_PATH).mkdir(parents=True, exist_ok=True)
Path(settings.BACKUP_PATH).mkdir(parents=True, exist_ok=True)