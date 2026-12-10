#!/usr/bin/env python3
"""
WSGI entrypoint for production (Gunicorn on Render).

Usage:
    gunicorn -w 4 -b 0.0.0.0:$PORT wsgi:app

This file exists because `app:app` is ambiguous in this repo: there is
both an `app.py` file and an `app/` package. Gunicorn resolves `app`
to the package (which only exposes `create_app()`), so it crashes with
"Failed to find attribute 'app' in 'app'". `wsgi:app` has no collision.
"""

import os

from dotenv import load_dotenv

# Load .env if present (local dev). On Render, real env vars take precedence
# and there is no .env file committed to git.
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

from app import create_app  # noqa: E402

app = create_app()
