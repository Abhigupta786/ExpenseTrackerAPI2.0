#!/usr/bin/env python3
"""
Main application entry point.
"""

import os
from dotenv import load_dotenv

# Load environment variables from the backend directory
dotenv_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
load_dotenv(dotenv_path)

# Verify environment variables are loaded
if not os.getenv('MONGODB_URI'):
    print(f"WARNING: MONGODB_URI not found in environment!")
    print(f"Looking in: {dotenv_path}")
    if os.path.exists(dotenv_path):
        print("Available environment variables:")
        with open(dotenv_path) as f:
            for line in f:
                if line.strip() and not line.startswith('#'):
                    print(f"  {line.strip()}")
    else:
        print(f".env file not found at {dotenv_path}")
        exit(1)

# Import the application factory
from app import create_app

# Create the Flask application instance
app = create_app()

if __name__ == '__main__':
    # Get configuration from environment
    port = int(os.getenv('PORT', 5000))
    host = os.getenv('HOST', '0.0.0.0')
    debug = os.getenv('DEBUG', 'False').lower() in ('true', '1', 't')

    print(f"Starting Expense Tracker API on {host}:{port}")
    print(f"Environment: {os.getenv('ENVIRONMENT', 'development')}")
    print(f"Debug mode: {debug}")

    # Run the application
    app.run(host=host, port=port, debug=debug)