"""
Global error handlers for the Expense Tracker API.
Provides consistent error responses across all endpoints.
"""

from flask import jsonify, current_app
from werkzeug.exceptions import HTTPException


def handle_404(error):
    """
    Handle 404 Not Found errors.

    Args:
        error: The error instance

    Returns:
        JSON response with 404 status
    """
    current_app.logger.warning(f"404 Not Found: {error.description}")
    return jsonify({
        'success': False,
        'message': 'Resource not found',
        'error': error.description if hasattr(error, 'description') else 'Not Found'
    }), 404


def handle_500(error):
    """
    Handle 500 Internal Server Error.

    Args:
        error: The error instance

    Returns:
        JSON response with 500 status
    """
    current_app.logger.error(f"500 Internal Server Error: {str(error)}")
    return jsonify({
        'success': False,
        'message': 'Internal server error',
        'error': 'An unexpected error occurred. Please try again later.'
    }), 500


def handle_validation_error(error):
    """
    Handle validation errors (422 Unprocessable Entity).

    Args:
        error: Error instance

    Returns:
        JSON response with 422 status
    """
    messages = getattr(error, 'messages', str(error))
    current_app.logger.warning(f"422 Validation Error: {messages}")
    return jsonify({
        'success': False,
        'message': 'Validation failed',
        'errors': messages if isinstance(messages, (list, dict)) else [str(messages)]
    }), 422


def handle_generic_exception(error):
    """
    Handle generic exceptions not caught by specific handlers.

    Args:
        error: Exception instance

    Returns:
        JSON response with appropriate status code
    """
    # Check if it's an HTTP exception
    if isinstance(error, HTTPException):
        current_app.logger.warning(f"HTTP Exception {error.code}: {error.description}")
        return jsonify({
            'success': False,
            'message': error.description,
            'error': error.description
        }), error.code

    # Log unexpected errors
    current_app.logger.error(f"Unexpected error: {str(error)}", exc_info=True)

    # Return generic error response
    return jsonify({
        'success': False,
        'message': 'An unexpected error occurred',
        'error': str(error) if current_app.debug else 'Internal server error'
    }), 500
