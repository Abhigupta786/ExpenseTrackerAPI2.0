import os
# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

class Config:
    """Base configuration."""

    # MongoDB Configuration
    MONGODB_URI = os.getenv('MONGODB_URI')

    # JWT Configuration
    SECRET_KEY = os.getenv('SECRET_KEY', 'fallback_secret_key_change_in_production')
    JWT_EXPIRY_HOURS = int(os.getenv('JWT_EXPIRY_HOURS', 1))
    JWT_REFRESH_EXPIRY_DAYS = int(os.getenv('JWT_REFRESH_EXPIRY_DAYS', 30))

    # CORS Configuration
    CORS_ORIGINS = os.getenv('CORS_ORIGINS', '*').split(',')

    # Application Configuration
    ENVIRONMENT = os.getenv('ENVIRONMENT', 'development')
    DEBUG = os.getenv('DEBUG', 'True').lower() in ('true', '1', 't')

    # Redis Configuration (optional, for rate limiting)
    REDIS_URL = os.getenv('REDIS_URL')

    @classmethod
    def validate(cls):
        """Validate that required environment variables are set."""
        required_vars = ['MONGODB_URI', 'SECRET_KEY']
        missing = [var for var in required_vars if not getattr(cls, var)]

        if missing:
            raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

        # Warn about weak secrets in production
        if cls.ENVIRONMENT == 'production' and cls.SECRET_KEY == 'your_super_secret_key_change_this_in_production':
            print("WARNING: Using default SECRET_KEY in production! Change it immediately.")

        return True

class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG = True

class ProductionConfig(Config):
    """Production configuration."""
    DEBUG = False

    @classmethod
    def validate(cls):
        """Additional validation for production."""
        super().validate()

        # Ensure CORS is not set to '*' in production
        if '*' in cls.CORS_ORIGINS:
            print("WARNING: CORS is set to allow all origins in production. Consider restricting to specific domains.")

        return True

def get_config():
    """Get configuration based on environment."""
    env = os.getenv('ENVIRONMENT', 'development')

    if env == 'production':
        return ProductionConfig()
    else:
        return DevelopmentConfig()

# Global config instance
config = get_config()
