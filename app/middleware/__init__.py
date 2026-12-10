"""
Middleware for the Expense Tracker API.
Includes error handling middleware.
"""

from .error_handler import (
    handle_404,
    handle_500,
    handle_validation_error,
    handle_generic_exception
)

__all__ = [
    'handle_404',
    'handle_500',
    'handle_validation_error',
    'handle_generic_exception'
]
