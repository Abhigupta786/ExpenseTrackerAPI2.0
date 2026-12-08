"""
Extensions for the Expense Tracker API.
"""

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Initialize limiter without app (will be initialized in app factory)
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["2000 per day", "500 per hour"]
)