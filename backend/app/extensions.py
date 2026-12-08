"""
Extensions for the Expense Tracker API.
"""

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import os

# Use Redis if available, otherwise memory storage with warning
storage_url = os.getenv('REDIS_URL')

if storage_url:
    # Use Redis backend
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=["2000 per day", "500 per hour"],
        storage_uri=storage_url
    )
else:
    # Use memory storage (only for development)
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=["2000 per day", "500 per hour"],
        storage_uri="memory://",
        strategies=["fixed-window"],
        default_function=lambda: "anonymous"
    )