"""
Authentication service.
Handles business logic for user authentication and authorization.
"""

from datetime import datetime, timedelta
from typing import Dict, Any, Tuple, Optional
from bson import ObjectId
import bcrypt
import jwt

from app.models.user import User
from app.utils.validators import validate_password, validate_username, validate_email
from app.utils.auth import generate_tokens, store_refresh_token, revoke_refresh_token
from app.utils.response import APIResponse


class AuthService:
    """Service for authentication and authorization operations."""

    def __init__(self, db):
        """
        Initialize authentication service.

        Args:
            db: Database instance from Flask app
        """
        self.users_collection = db['Users']
        self.login_attempts_collection = db['LoginAttempts']
        self.refresh_tokens_collection = db['RefreshTokens']
        self.blacklisted_tokens_collection = db['BlacklistedTokens']

    def register_user(self, username: str, email: str, password: str) -> Tuple[bool, str, Dict]:
        """
        Register a new user.

        Args:
            username: Username
            email: Email address
            password: Plain text password

        Returns:
            (success, message, data)
        """
        try:
            # Validate inputs
            is_valid_username, username_msg = validate_username(username)
            if not is_valid_username:
                return False, f"Invalid username: {username_msg}", {}

            if not validate_email(email):
                return False, "Invalid email format", {}

            is_valid_password, password_msg = validate_password(password)
            if not is_valid_password:
                return False, f"Invalid password: {password_msg}", {}

            # Check if user already exists
            existing_user = self.users_collection.find_one({
                '$or': [
                    {'username': username},
                    {'email': email}
                ]
            })

            if existing_user:
                return False, "User already exists", {}

            # Create user
            user = User.create_from_registration(username, email, password)

            # Insert into database
            result = self.users_collection.insert_one(user.to_dict(include_password=True))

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

            return True, "User registered successfully", response_data

        except Exception as e:
            return False, f"Registration failed: {str(e)}", {}

    def login_user(self, username: str, password: str) -> Tuple[bool, str, Dict]:
        """
        Authenticate a user.

        Args:
            username: Username
            password: Plain text password

        Returns:
            (success, message, data)
        """
        try:
            # Check login attempts
            allowed, attempt_msg = self.check_login_attempts(username)
            if not allowed:
                return False, attempt_msg, {}

            # Find user
            user_data = self.users_collection.find_one({'username': username})

            if user_data and User.verify_password(password, user_data['password']):
                # Successful login - reset attempts
                self.record_login_attempt(username, True)

                # Generate tokens
                access_token, refresh_token = generate_tokens(
                    user_data['_id'],
                    username,
                    user_data.get('role', 'user')
                )

                # Store refresh token
                store_refresh_token(user_data['_id'], refresh_token)

                # Update last login time
                self.users_collection.update_one(
                    {'_id': user_data['_id']},
                    {'$set': {'lastLogin': datetime.utcnow()}}
                )

                # Prepare response data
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

                return True, "Login successful", response_data

            # Failed login attempt
            self.record_login_attempt(username, False)
            return False, "Invalid credentials", {}

        except Exception as e:
            return False, f"Login failed: {str(e)}", {}

    def refresh_tokens(self, refresh_token: str) -> Tuple[bool, str, Dict]:
        """
        Refresh access token using refresh token.

        Args:
            refresh_token: Refresh token

        Returns:
            (success, message, data)
        """
        try:
            from app.utils.auth import validate_refresh_token

            # Validate refresh token
            is_valid, result = validate_refresh_token(refresh_token)
            if not is_valid:
                return False, result, {}

            # Get user data
            user_data = self.users_collection.find_one({'_id': ObjectId(result['user_id'])})
            if not user_data:
                return False, "User not found", {}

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

            return True, "Token refreshed successfully", response_data

        except Exception as e:
            return False, f"Token refresh failed: {str(e)}", {}

    def logout_user(self, access_token: str, refresh_token: Optional[str] = None) -> Tuple[bool, str]:
        """
        Logout user by blacklisting tokens.

        Args:
            access_token: Access token to blacklist
            refresh_token: Refresh token to revoke (optional)

        Returns:
            (success, message)
        """
        try:
            from app.utils.auth import blacklist_token

            if access_token:
                blacklist_token(access_token)

            if refresh_token:
                revoke_refresh_token(refresh_token)

            return True, "Logged out successfully"

        except Exception as e:
            return False, f"Logout failed: {str(e)}"

    def check_login_attempts(self, username: str) -> Tuple[bool, str]:
        """
        Check if user has exceeded login attempts.

        Args:
            username: Username to check

        Returns:
            (allowed, message)
        """
        attempts = self.login_attempts_collection.find_one({'username': username})

        if attempts:
            # Check if account is locked
            locked_until = attempts.get('locked_until')
            if locked_until and locked_until > datetime.utcnow():
                remaining = (locked_until - datetime.utcnow()).seconds // 60
                return False, f"Account locked. Try again in {remaining} minutes."

            # Check attempt count
            if attempts.get('count', 0) >= 5:
                # Lock for 15 minutes
                locked_until = datetime.utcnow() + timedelta(minutes=15)
                self.login_attempts_collection.update_one(
                    {'username': username},
                    {'$set': {'locked_until': locked_until}}
                )
                return False, "Too many failed attempts. Account locked for 15 minutes."

        return True, "OK"

    def record_login_attempt(self, username: str, success: bool):
        """
        Record a login attempt.

        Args:
            username: Username
            success: Whether login was successful
        """
        if success:
            # Reset attempts on successful login
            self.login_attempts_collection.update_one(
                {'username': username},
                {'$set': {'count': 0, 'last_attempt': datetime.utcnow(), 'locked_until': None}},
                upsert=True
            )
        else:
            # Increment failed attempts
            self.login_attempts_collection.update_one(
                {'username': username},
                {'$inc': {'count': 1}, '$set': {'last_attempt': datetime.utcnow()}},
                upsert=True
            )

    def validate_access_token(self, token: str) -> Tuple[bool, str, Optional[Dict]]:
        """
        Validate an access token.

        Args:
            token: Access token

        Returns:
            (is_valid, message, payload)
        """
        try:
            import os
            import jwt

            # Check if token is blacklisted
            if self.blacklisted_tokens_collection.find_one({'token': token}):
                return False, "Token has been revoked", None

            # Decode token
            payload = jwt.decode(token, os.getenv('SECRET_KEY'), algorithms=['HS256'])

            # Verify token type
            if payload.get('type') != 'access':
                return False, "Invalid token type", None

            return True, "Token is valid", payload

        except jwt.ExpiredSignatureError:
            return False, "Token expired", None
        except jwt.InvalidTokenError:
            return False, "Invalid token", None
        except Exception as e:
            return False, f"Token validation error: {str(e)}", None
