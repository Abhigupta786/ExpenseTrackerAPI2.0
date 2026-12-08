#!/usr/bin/env python3
"""
Application entry point.
Run with: python run.py
"""

import os

try:
    from dotenv import load_dotenv  # type: ignore[import-not-found]
except ModuleNotFoundError:
    def load_dotenv(*args, **kwargs):
        return False

# Load environment variables from .env file
load_dotenv()

from app import create_app

app = create_app()

if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    host = os.getenv('HOST', '0.0.0.0')

    print(f"Starting Expense Tracker API on {host}:{port}")
    print(f"Environment: {os.getenv('ENVIRONMENT', 'development')}")
    print(f"Debug mode: {os.getenv('DEBUG', 'False').lower() in ('true', '1', 't')}")

    app.run(
        host=host,
        port=port,
        debug=os.getenv('DEBUG', 'False').lower() in ('true', '1', 't')
    )