#!/usr/bin/env python3
"""
Main application entry point.
"""

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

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