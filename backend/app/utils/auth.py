from functools import wraps
from flask import request, jsonify, current_app
import jwt
from app.config import config
from datetime import datetime, timedelta
import uuid
from bson import ObjectId

def generate_tokens(user_id, username, role):
    """
    Generate access and refresh tokens.

    Args:
        user_id: User's MongoDB ObjectId
        username: Username
        role: User role

    Returns:
        (access_token, refresh_token)
    """
    # Access token (1 hour expiry)
    access_token = jwt.encode(
        {
            'user_id': str(user_id),
            'username': username,
            'role': role,
            'type': 'access',
            'exp': datetime.utcnow() + timedelta(hours=config.JWT_EXPIRY_HOURS),
            'iat': datetime.utcnow()
        },
        config.SECRET_KEY,
        algorithm='HS256'
    )

    # Refresh token (30 days expiry)
    refresh_token = jwt.encode(
        {
            'user_id': str(user_id),
            'jti': str(uuid.uuid4()),  # Unique identifier for refresh token
            'type': 'refresh',
            'exp': datetime.utcnow() + timedelta(days=config.JWT_REFRESH_EXPIRY_DAYS),
            'iat': datetime.utcnow()
        },
        config.SECRET_KEY,
        algorithm='HS256'
    )

    return access_token, refresh_token

def token_required(f):
    """
    Decorator for routes that require JWT authentication.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token:
            return jsonify({'success': False, 'message': 'Token missing!'}), 403

        # Strip 'Bearer ' prefix if present
        if token.startswith('Bearer '):
            token = token[7:]

        # Check if token is blacklisted
        if current_app.blacklisted_tokens_collection.find_one({'token': token}):
            return jsonify({'success': False, 'message': 'Token has been revoked!'}), 403

        try:
            data = jwt.decode(token, config.SECRET_KEY, algorithms=['HS256'])
            # Verify token type
            if data.get('type') != 'access':
                return jsonify({'success': False, 'message': 'Invalid token type!'}), 403

            # Set user data on request object
            request.user = data
        except jwt.ExpiredSignatureError:
            return jsonify({'success': False, 'message': 'Token expired!'}), 403
        except jwt.InvalidTokenError:
            return jsonify({'success': False, 'message': 'Invalid Token!'}), 403
        except Exception as e:
            return jsonify({'success': False, 'message': f'Token error: {str(e)}'}), 403

        return f(*args, **kwargs)

    return decorated

def admin_required(f):
    """
    Decorator for routes that require admin privileges.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if not hasattr(request, 'user'):
            return jsonify({'success': False, 'message': 'Authentication required!'}), 403

        if request.user.get('role') != 'admin':
            return jsonify({'success': False, 'message': 'Admin privileges required!'}), 403

        return f(*args, **kwargs)

    return decorated

def check_login_attempts(username):
    """
    Check if user has exceeded login attempts.

    Args:
        username: Username to check

    Returns:
        (allowed, message)
    """
    attempts = current_app.login_attempts_collection.find_one({'username': username})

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
            current_app.login_attempts_collection.update_one(
                {'username': username},
                {'$set': {'locked_until': locked_until}}
            )
            return False, "Too many failed attempts. Account locked for 15 minutes."

    return True, "OK"

def record_login_attempt(username, success):
    """
    Record a login attempt.

    Args:
        username: Username
        success: Whether login was successful
    """
    if success:
        # Reset attempts on successful login
        current_app.login_attempts_collection.update_one(
            {'username': username},
            {'$set': {'count': 0, 'last_attempt': datetime.utcnow(), 'locked_until': None}},
            upsert=True
        )
    else:
        # Increment failed attempts
        current_app.login_attempts_collection.update_one(
            {'username': username},
            {'$inc': {'count': 1}, '$set': {'last_attempt': datetime.utcnow()}},
            upsert=True
        )

def store_refresh_token(user_id, refresh_token):
    """
    Store refresh token in database.

    Args:
        user_id: User's MongoDB ObjectId
        refresh_token: Refresh token string
    """
    current_app.refresh_tokens_collection.insert_one({
        'user_id': str(user_id),
        'token': refresh_token,
        'created_at': datetime.utcnow(),
        'expires_at': datetime.utcnow() + timedelta(days=config.JWT_REFRESH_EXPIRY_DAYS)
    })

def revoke_refresh_token(token):
    """
    Revoke (blacklist) a refresh token.

    Args:
        token: Refresh token to revoke
    """
    # Remove from refresh tokens collection
    current_app.refresh_tokens_collection.delete_one({'token': token})

    # Add to blacklist
    current_app.blacklisted_tokens_collection.insert_one({
        'token': token,
        'blacklisted_at': datetime.utcnow(),
        'reason': 'refresh_token_revoked'
    })

def blacklist_token(token):
    """
    Add token to blacklist.

    Args:
        token: Token to blacklist
    """
    # Strip 'Bearer ' prefix if present
    if token.startswith('Bearer '):
        token = token[7:]

    current_app.blacklisted_tokens_collection.insert_one({
        'token': token,
        'blacklisted_at': datetime.utcnow(),
        'reason': 'user_logout'
    })

def validate_refresh_token(refresh_token):
    """
    Validate a refresh token.

    Args:
        refresh_token: Refresh token to validate

    Returns:
        (is_valid, payload or error_message)
    """
    try:
        # Decode token
        payload = jwt.decode(refresh_token, config.SECRET_KEY, algorithms=['HS256'])

        # Check token type
        if payload.get('type') != 'refresh':
            return False, "Invalid token type"

        # Check if token is blacklisted
        if current_app.blacklisted_tokens_collection.find_one({'token': refresh_token}):
            return False, "Token has been revoked"

        # Check if token exists in refresh tokens collection
        token_record = current_app.refresh_tokens_collection.find_one({'token': refresh_token})
        if not token_record:
            return False, "Refresh token not found"

        return True, payload

    except jwt.ExpiredSignatureError:
        return False, "Refresh token expired"
    except jwt.InvalidTokenError:
        return False, "Invalid refresh token"
    except Exception as e:
        return False, f"Token validation error: {str(e)}"
