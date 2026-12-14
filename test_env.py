#!/usr/bin/env python3
"""
Test script to verify environment variables are loaded correctly.
"""

import os
import sys
from dotenv import load_dotenv

# Windows cp1252 consoles can't encode ✓/✗ — force UTF-8 output
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Load environment variables from the backend directory
dotenv_path = os.path.join(os.path.dirname(__file__), '.env')
load_dotenv(dotenv_path)

print("=" * 60)
print("Environment Configuration Test")
print("=" * 60)

# Check if .env file exists
if os.path.exists(dotenv_path):
    print(f"✓ .env file found at: {dotenv_path}")
else:
    print(f"✗ .env file NOT found at: {dotenv_path}")
    sys.exit(1)

print(f"Working directory: {os.getcwd()}")
print(f"Python executable: {sys.executable}")

print("\nLoaded environment variables:")
print("-" * 60)

# List important environment variables
env_vars = [
    'MONGODB_URI',
    'SECRET_KEY',
    'JWT_EXPIRY_HOURS',
    'JWT_REFRESH_EXPIRY_DAYS',
    'CORS_ORIGINS',
    'ENVIRONMENT',
    'DEBUG',
    'REDIS_URL'
]

for var in env_vars:
    value = os.getenv(var)
    if value:
        # Mask sensitive values
        if 'MONGODB_URI' in var or 'SECRET_KEY' in var:
            display_value = value[:20] + '...' + value[-10:] if len(value) > 30 else "***"
        else:
            display_value = value
        print(f"✓ {var:30s} = {display_value}")
    else:
        print(f"✗ {var:30s} = <NOT SET>")

print("=" * 60)

# Verify required variables
required_vars = ['MONGODB_URI', 'SECRET_KEY']
missing = [var for var in required_vars if not os.getenv(var)]

if missing:
    print(f"\n✗ ERROR: Missing required environment variables: {', '.join(missing)}")
    print(f"Please ensure your .env file has these values.")
    sys.exit(1)
else:
    print(f"\n✓ All required environment variables are set!")
    print("\nYou can now run: python app.py")

sys.exit(0)
