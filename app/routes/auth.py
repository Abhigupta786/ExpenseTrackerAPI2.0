"""
Authentication routes for the Expense Tracker API.
Handles user registration, login, token refresh, and logout.
"""

from flask import Blueprint, request, current_app
from app.models.user import User
from app.utils.auth import (
    token_required,
    generate_tokens,
    check_login_attempts,
    record_login_attempt,
    store_refresh_token,
    validate_refresh_token,
    revoke_refresh_token,
    blacklist_token
)
from app.utils.validators import sanitize_mongo_input
from app.utils.response import APIResponse
from app.extensions import limiter
from bson import ObjectId
import datetime

# Create authentication blueprint
auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


@auth_bp.route('/signup', methods=['POST'])
@limiter.limit("3000 per hour")
def signup():
    """
    User registration endpoint.

    POST /api/v1/auth/signup
    Request body:
        {
            "username": "string",
            "email": "string",
            "password": "string"
        }

    Returns:
        {
            "success": true,
            "message": "User registered successfully",
            "data": {
                "access_token": "string",
                "refresh_token": "string",
                "user": {...}
            }
        }
    """
    # Check for JSON body
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    # Sanitize input to prevent NoSQL injection
    data = sanitize_mongo_input(request.json)

    username = data.get('username')
    email = data.get('email')
    password = data.get('password')

    # Validate required fields
    if not username or not email or not password:
        return APIResponse.bad_request("All fields are required")

    try:
        # Create user from registration data
        user = User.create_from_registration(username, email, password)

        # Validate user data
        is_valid, validation_msg = user.validate()
        if not is_valid:
            return APIResponse.validation_error([validation_msg])

        # Check if user already exists
        existing_user = current_app.users_collection.find_one({
            '$or': [
                {'username': username},
                {'email': email}
            ]
        })

        if existing_user:
            return APIResponse.conflict("User already exists")

        # Insert user into database
        result = current_app.users_collection.insert_one(user.to_dict(include_password=True))

        # Generate tokens
        access_token, refresh_token = generate_tokens(result.inserted_id, username, 'user')

        # Store refresh token
        store_refresh_token(result.inserted_id, refresh_token)

        # Prepare response data
        response_data = {
            'access_token': access_token,
            'refresh_token': refresh_token,
            'user': {
                'id': str(result.inserted_id),
                'username': username,
                'email': email,
                'role': 'user',
                'dateJoined': user.date_joined.isoformat()
            }
        }

        return APIResponse.success(response_data, "User registered successfully", 201)

    except Exception as e:
        current_app.logger.error(f"Signup error: {e}")
        return APIResponse.server_error(f"Registration failed: {str(e)}")


@auth_bp.route('/login', methods=['POST'])
@limiter.limit("500 per minute")
def login():
    """
    User login endpoint with security features.

    POST /api/v1/auth/login
    Request body:
        {
            "username": "string",
            "password": "string"
        }

    Returns:
        {
            "success": true,
            "message": "Login successful",
            "data": {
                "access_token": "string",
                "refresh_token": "string",
                "user": {...}
            }
        }
    """
    # Check for JSON body
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    # Sanitize input
    data = sanitize_mongo_input(request.json)

    username = data.get('username')
    password = data.get('password')

    # Validate required fields
    if not username or not password:
        return APIResponse.bad_request("Username and password are required")

    try:
        # Check login attempts
        allowed, attempt_msg = check_login_attempts(username)
        if not allowed:
            return APIResponse.forbidden(attempt_msg)

        # Find user
        user_data = current_app.users_collection.find_one({'username': username})

        if user_data and User.verify_password(password, user_data['password']):
            # Successful login - reset attempts
            record_login_attempt(username, True)

            # Generate tokens
            access_token, refresh_token = generate_tokens(
                user_data['_id'],
                username,
                user_data.get('role', 'user')
            )

            # Store refresh token
            store_refresh_token(user_data['_id'], refresh_token)

            # Update last login time
            current_app.users_collection.update_one(
                {'_id': user_data['_id']},
                {'$set': {'lastLogin': datetime.datetime.utcnow()}}
            )

            # Prepare response
            response_data = {
                'access_token': access_token,
                'refresh_token': refresh_token,
                'user': {
                    'id': str(user_data['_id']),
                    'username': username,
                    'email': user_data['email'],
                    'role': user_data.get('role', 'user')
                }
            }

            return APIResponse.success(response_data, "Login successful")

        # Failed login attempt
        record_login_attempt(username, False)
        return APIResponse.unauthorized("Invalid credentials")

    except Exception as e:
        current_app.logger.error(f"Login error: {e}")
        return APIResponse.server_error(f"Login failed: {str(e)}")


@auth_bp.route('/refresh', methods=['POST'])
@limiter.limit("1000 per minute")
def refresh():
    """
    Refresh access token using refresh token.

    POST /api/v1/auth/refresh
    Request body:
        {
            "refresh_token": "string"
        }

    Returns:
        {
            "success": true,
            "message": "Token refreshed successfully",
            "data": {
                "access_token": "string",
                "refresh_token": "string"
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    refresh_token = request.json.get('refresh_token')
    if not refresh_token:
        return APIResponse.bad_request("Refresh token is required")

    try:
        # Validate refresh token
        is_valid, result = validate_refresh_token(refresh_token)
        if not is_valid:
            return APIResponse.unauthorized(result)

        # Get user data
        user_data = current_app.users_collection.find_one({'_id': ObjectId(result['user_id'])})
        if not user_data:
            return APIResponse.not_found("User not found")

        # Generate new tokens
        new_access_token, new_refresh_token = generate_tokens(
            user_data['_id'],
            user_data['username'],
            user_data.get('role', 'user')
        )

        # Revoke old refresh token and store new one
        revoke_refresh_token(refresh_token)
        store_refresh_token(user_data['_id'], new_refresh_token)

        response_data = {
            'access_token': new_access_token,
            'refresh_token': new_refresh_token
        }

        return APIResponse.success(response_data, "Token refreshed successfully")

    except Exception as e:
        current_app.logger.error(f"Token refresh error: {e}")
        return APIResponse.server_error(f"Token refresh failed: {str(e)}")


@auth_bp.route('/logout', methods=['POST'])
@token_required
@limiter.limit("1000 per minute")
def logout():
    """
    Logout user by blacklisting tokens.

    POST /api/v1/auth/logout
    Headers:
        Authorization: Bearer <access_token>
    Request body (optional):
        {
            "refresh_token": "string"
        }

    Returns:
        {
            "success": true,
            "message": "Logged out successfully"
        }
    """
    try:
        access_token = request.headers.get('Authorization')
        refresh_token = request.json.get('refresh_token') if request.json else None

        if access_token:
            blacklist_token(access_token)

        if refresh_token:
            revoke_refresh_token(refresh_token)

        return APIResponse.success(message="Logged out successfully")

    except Exception as e:
        current_app.logger.error(f"Logout error: {e}")
        return APIResponse.server_error(f"Logout failed: {str(e)}")


@auth_bp.route('/validate', methods=['GET'])
@token_required
def validate():
    """
    Validate current access token.

    GET /api/v1/auth/validate
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Token is valid",
            "data": {
                "user": {...}
            }
        }
    """
    try:
        user_data = current_app.users_collection.find_one({
            'username': request.user['username']
        })

        if not user_data:
            return APIResponse.not_found("User not found")

        response_data = {
            'user': {
                'id': str(user_data['_id']),
                'username': user_data['username'],
                'email': user_data['email'],
                'role': user_data.get('role', 'user')
            }
        }

        return APIResponse.success(response_data, "Token is valid")

    except Exception as e:
        current_app.logger.error(f"Token validation error: {e}")
        return APIResponse.server_error(f"Token validation failed: {str(e)}")


@auth_bp.route('/health', methods=['GET'])
def health_check():
    """
    Authentication service health check.

    GET /api/v1/auth/health

    Returns:
        {
            "success": true,
            "message": "Authentication service is healthy",
            "data": {
                "status": "healthy",
                "timestamp": "ISO datetime",
                "service": "auth-service",
                "version": "1.0.0"
            }
        }
    """
    checks = {
        'database': 'healthy',
        'service': 'healthy'
    }

    try:
        # Check database connection
        current_app.db.command('ping')
    except Exception as e:
        checks['database'] = 'unhealthy'
        current_app.logger.error(f'Database health check failed: {e}')

    all_healthy = all(v == 'healthy' for v in checks.values())

    status = {
        'status': 'healthy' if all_healthy else 'unhealthy',
        'checks': checks,
        'timestamp': datetime.datetime.utcnow().isoformat(),
        'service': 'auth-service',
        'version': '1.0.0'
    }

    if all_healthy:
        return APIResponse.success(status, "Authentication service is healthy")
    else:
        return APIResponse.server_error(status)