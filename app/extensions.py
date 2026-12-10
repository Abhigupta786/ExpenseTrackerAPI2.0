"""
Extensions for the Expense Tracker API.
"""

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import os

# Use Redis if available, otherwise memory storage with warning
storage_url = os.getenv('REDIS_URL')
storage = storage_url if storage_url else "memory://"

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["2000 per day", "500 per hour"],
    storage_uri=storage,
    storage_options={"host": storage_url.replace("redis://", "").replace("/0", "")} if storage_url else None
)