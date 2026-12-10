from flask import jsonify

class APIResponse:
    """Standardized API response format."""

    @staticmethod
    def success(data=None, message="Success", status=200):
        """
        Create a successful response.

        Args:
            data: Response data
            message: Success message
            status: HTTP status code

        Returns:
            Flask response tuple
        """
        response = {
            'success': True,
            'message': message,
            'data': data
        }
        return jsonify(response), status

    @staticmethod
    def error(message="Error occurred", errors=None, status=400):
        """
        Create an error response.

        Args:
            message: Error message
            errors: List of validation errors
            status: HTTP status code

        Returns:
            Flask response tuple
        """
        response = {
            'success': False,
            'message': message,
            'errors': errors or []
        }
        return jsonify(response), status

    @staticmethod
    def paginated(data, page, per_page, total, message="Success"):
        """
        Create a paginated response.

        Args:
            data: List of items
            page: Current page number
            per_page: Items per page
            total: Total number of items
            message: Success message

        Returns:
            Flask response tuple
        """
        response = {
            'success': True,
            'message': message,
            'data': data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        }
        return jsonify(response), 200

    @staticmethod
    def unauthorized(message="Unauthorized"):
        """Create an unauthorized response."""
        return APIResponse.error(message, status=401)

    @staticmethod
    def forbidden(message="Forbidden"):
        """Create a forbidden response."""
        return APIResponse.error(message, status=403)

    @staticmethod
    def not_found(message="Resource not found"):
        """Create a not found response."""
        return APIResponse.error(message, status=404)

    @staticmethod
    def bad_request(message="Bad request"):
        """Create a bad request response."""
        return APIResponse.error(message, status=400)

    @staticmethod
    def validation_error(errors):
        """Create a validation error response."""
        return APIResponse.error("Validation failed", errors, 422)

    @staticmethod
    def conflict(message="Resource conflict"):
        """Create a conflict response."""
        return APIResponse.error(message, status=409)

    @staticmethod
    def server_error(message="Internal server error"):
        """Create an internal server error response."""
        return APIResponse.error(message, status=500)