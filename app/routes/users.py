"""
User management routes for the Expense Tracker API.
Handles user profile, preferences, and user-related operations.
"""

from flask import Blueprint, request, current_app
from app.utils.auth import token_required, admin_required
from app.utils.response import APIResponse
from bson import ObjectId
import datetime

# Create users blueprint
users_bp = Blueprint('users', __name__, url_prefix='/users')


@users_bp.route('/', methods=['GET'])
@token_required
def get_user_profile():
    """
    Get current user's profile.

    GET /api/v1/users/
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "User profile retrieved",
            "data": {
                "user": {...}
            }
        }
    """
    try:
        username = request.user['username']
        user_data = current_app.users_collection.find_one(
            {'username': username},
            {'password': 0}  # Exclude password
        )

        if not user_data:
            return APIResponse.not_found("User not found")

        # Convert ObjectId to string
        user_data['id'] = str(user_data.pop('_id'))

        # Format dates for API response
        if user_data.get('dateJoined'):
            user_data['dateJoined'] = user_data['dateJoined'].isoformat()
        if user_data.get('lastLogin'):
            user_data['lastLogin'] = user_data['lastLogin'].isoformat()
        if user_data.get('createdAt'):
            user_data['createdAt'] = user_data['createdAt'].isoformat()
        if user_data.get('updatedAt'):
            user_data['updatedAt'] = user_data['updatedAt'].isoformat()

        return APIResponse.success({'user': user_data}, "User profile retrieved")

    except Exception as e:
        current_app.logger.error(f"Get user profile error: {e}")
        return APIResponse.server_error(f"Failed to retrieve user profile: {str(e)}")


@users_bp.route('/profile', methods=['PUT'])
@token_required
def update_user_profile():
    """
    Update current user's profile.

    PUT /api/v1/users/profile
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "email": "string" (optional),
            "preferences": {} (optional)
        }

    Returns:
        {
            "success": true,
            "message": "Profile updated successfully",
            "data": {
                "user": {...}
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    try:
        username = request.user['username']
        update_data = {}

        # Update email if provided
        if 'email' in request.json:
            email = request.json['email'].strip()
            if email:
                # Check if email is already in use by another user
                existing_user = current_app.users_collection.find_one({
                    'email': email,
                    'username': {'$ne': username}  # Exclude current user
                })
                if existing_user:
                    return APIResponse.conflict("Email is already in use")
                update_data['email'] = email

        # Update preferences if provided
        if 'preferences' in request.json:
            update_data['preferences'] = request.json['preferences']

        # Update other fields if provided
        allowed_fields = ['displayName', 'avatar', 'phone']
        for field in allowed_fields:
            if field in request.json:
                update_data[field] = request.json[field]

        if not update_data:
            return APIResponse.bad_request("No valid fields to update")

        # Add update timestamp
        update_data['updatedAt'] = datetime.datetime.utcnow()

        # Update user in database
        result = current_app.users_collection.update_one(
            {'username': username},
            {'$set': update_data}
        )

        if result.matched_count == 0:
            return APIResponse.not_found("User not found")

        # Get updated user data
        user_data = current_app.users_collection.find_one(
            {'username': username},
            {'password': 0}
        )

        if user_data:
            user_data['id'] = str(user_data.pop('_id'))
            # Format dates
            for date_field in ['dateJoined', 'lastLogin', 'createdAt', 'updatedAt']:
                if user_data.get(date_field):
                    user_data[date_field] = user_data[date_field].isoformat()

        return APIResponse.success({'user': user_data}, "Profile updated successfully")

    except Exception as e:
        current_app.logger.error(f"Update profile error: {e}")
        return APIResponse.server_error(f"Failed to update profile: {str(e)}")


@users_bp.route('/change-password', methods=['POST'])
@token_required
def change_password():
    """
    Change current user's password.

    POST /api/v1/users/change-password
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "currentPassword": "string",
            "newPassword": "string"
        }

    Returns:
        {
            "success": true,
            "message": "Password changed successfully"
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    current_password = request.json.get('currentPassword')
    new_password = request.json.get('newPassword')

    if not current_password or not new_password:
        return APIResponse.bad_request("Current password and new password are required")

    try:
        username = request.user['username']

        # Get user data with password
        user_data = current_app.users_collection.find_one({'username': username})

        if not user_data:
            return APIResponse.not_found("User not found")

        # Verify current password
        from app.models.user import User
        if not User.verify_password(current_password, user_data['password']):
            return APIResponse.unauthorized("Current password is incorrect")

        # Validate new password
        from app.utils.validators import validate_password
        is_valid, message = validate_password(new_password)
        if not is_valid:
            return APIResponse.validation_error([f"newPassword: {message}"])

        # Hash new password
        hashed_password = User.hash_password(new_password)

        # Update password
        result = current_app.users_collection.update_one(
            {'username': username},
            {
                '$set': {
                    'password': hashed_password,
                    'updatedAt': datetime.datetime.utcnow()
                }
            }
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to update password")

        return APIResponse.success(message="Password changed successfully")

    except Exception as e:
        current_app.logger.error(f"Change password error: {e}")
        return APIResponse.server_error(f"Failed to change password: {str(e)}")


@users_bp.route('/list', methods=['GET'])
@token_required
def list_users():
    """
    List all users (excluding sensitive data).

    GET /api/v1/users/list
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Users list retrieved",
            "data": {
                "users": [...]
            }
        }
    """
    try:
        # Get pagination parameters
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))

        # Validate pagination
        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:
            per_page = 20

        skip = (page - 1) * per_page

        # Query users (exclude sensitive data)
        cursor = current_app.users_collection.find(
            {},
            {
                'password': 0,
                'email': 0,
                'lastLogin': 0,
                'createdAt': 0,
                'updatedAt': 0
            }
        ).sort('username', 1).skip(skip).limit(per_page)

        users = []
        for user_data in cursor:
            user_data['id'] = str(user_data.pop('_id'))
            # Format dateJoined
            if user_data.get('dateJoined'):
                user_data['dateJoined'] = user_data['dateJoined'].isoformat()
            users.append(user_data)

        # Get total count for pagination
        total = current_app.users_collection.count_documents({})

        response_data = {
            'users': users,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        }

        return APIResponse.success(response_data, "Users list retrieved")

    except Exception as e:
        current_app.logger.error(f"List users error: {e}")
        return APIResponse.server_error(f"Failed to retrieve users list: {str(e)}")

@users_bp.route('/fetchAllNames', methods=['GET'])
@token_required
def fetch_all_names():
    """
    Fetch all registered usernames.

    GET /api/v1/users/fetchAllNames
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Names fetched successfully",
            "data": {
                "names": [...]
            }
        }
    """
    try:
        # Fetch all usernames, sorted alphabetically
        cursor = current_app.users_collection.find(
            {},
            {'_id': 0, 'username': 1}
        ).sort('username', 1)

        names = [
            user['username']
            for user in cursor
            if user.get('username')
        ]

        return APIResponse.success(
            {'names': names},
            "Names fetched successfully"
        )

    except Exception as e:
        current_app.logger.error(f"Fetch all names error: {e}")
        return APIResponse.server_error(
            f"Failed to fetch names: {str(e)}"
        )

@users_bp.route('/search', methods=['GET'])
@token_required
def search_users():
    """
    Search users by username (for adding to groups).

    GET /api/v1/users/search?q=<search_query>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Users search results",
            "data": {
                "users": [...]
            }
        }
    """
    query = request.args.get('q', '').strip()

    if not query or len(query) < 2:
        return APIResponse.bad_request("Search query must be at least 2 characters")

    try:
        # Search for users (case-insensitive, partial match)
        cursor = current_app.users_collection.find(
            {
                'username': {'$regex': f'^{query}', '$options': 'i'}
            },
            {
                '_id': 1,
                'username': 1
            }
        ).limit(10)

        users = []
        for user_data in cursor:
            users.append({
                'id': str(user_data['_id']),
                'username': user_data['username']
            })

        return APIResponse.success({'users': users}, "Users search results")

    except Exception as e:
        current_app.logger.error(f"Search users error: {e}")
        return APIResponse.server_error(f"Failed to search users: {str(e)}")



@users_bp.route('/stats', methods=['GET'])
@token_required
def get_user_stats():
    """
    Get statistics for current user.

    GET /api/v1/users/stats
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "User statistics retrieved",
            "data": {
                "stats": {...}
            }
        }
    """
    try:
        username = request.user['username']

        # Count groups user belongs to
        groups_count = current_app.groups_collection.count_documents({
            'members': username
        })

        # Count expenses where user is involved
        expenses_count = current_app.expenses_collection.count_documents({
            '$or': [
                {'paidBy': username},
                {'share.member': username}
            ],
            'isDeleted': False
        })

        # Calculate total amounts
        total_paid_cursor = current_app.expenses_collection.aggregate([
            {'$match': {'paidBy': username, 'isDeleted': False}},
            {'$group': {'_id': None, 'total': {'$sum': '$amount'}}}
        ])

        total_paid_result = list(total_paid_cursor)
        total_paid = total_paid_result[0]['total'] if total_paid_result else 0

        # Get user's active debts (expenses where they owe money)
        debts_cursor = current_app.expenses_collection.aggregate([
            {'$match': {
                'share.member': username,
                'paidBy': {'$ne': username},
                'isDeleted': False,
                'isPaid': False
            }},
            {'$unwind': '$share'},
            {'$match': {'share.member': username}},
            {'$group': {'_id': None, 'total': {'$sum': '$share.amount'}}}
        ])

        debts_result = list(debts_cursor)
        total_debts = debts_result[0]['total'] if debts_result else 0

        # Get user's active credits (expenses where others owe them)
        credits_cursor = current_app.expenses_collection.aggregate([
            {'$match': {
                'paidBy': username,
                'isDeleted': False,
                'isPaid': False
            }},
            {'$unwind': '$share'},
            {'$match': {'share.member': {'$ne': username}}},
            {'$group': {'_id': None, 'total': {'$sum': '$share.amount'}}}
        ])

        credits_result = list(credits_cursor)
        total_credits = credits_result[0]['total'] if credits_result else 0

        stats = {
            'groupsCount': groups_count,
            'expensesCount': expenses_count,
            'totalPaid': round(total_paid, 2),
            'totalDebts': round(total_debts, 2),
            'totalCredits': round(total_credits, 2),
            'netBalance': round(total_credits - total_debts, 2)
        }

        return APIResponse.success({'stats': stats}, "User statistics retrieved")

    except Exception as e:
        current_app.logger.error(f"Get user stats error: {e}")
        return APIResponse.server_error(f"Failed to retrieve user statistics: {str(e)}")
