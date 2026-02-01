from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    """Application configuration settings."""
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/voice_ai"
    
    # AI Service Configuration
    AI_SERVICE_FAILURE_RATE: float = 0.25
    AI_SERVICE_MIN_LATENCY: float = 1.0
    AI_SERVICE_MAX_LATENCY: float = 3.0
    
    # Retry Strategy
    MAX_RETRY_ATTEMPTS: int = 5
    INITIAL_RETRY_DELAY: float = 1.0
    MAX_RETRY_DELAY: float = 16.0
    RETRY_JITTER: float = 0.1
    
    # Application Settings
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8000"]
    APP_NAME: str = "Voice AI Microservice"
    VERSION: str = "1.0.0"
    
    # Performance
    MAX_PACKET_RESPONSE_MS: int = 50
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
