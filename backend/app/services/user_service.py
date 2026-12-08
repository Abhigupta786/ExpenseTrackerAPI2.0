"""
User service.
Handles business logic for user operations.
"""

from datetime import datetime
from typing import Dict, Any, List, Optional
from bson import ObjectId

from app.models.user import User
from app.utils.validators import validate_email, validate_username
from app.utils.response import APIResponse


class UserService:
    """Service for user operations."""

    def __init__(self, db):
        """
        Initialize user service.

        Args:
            db: Database instance from Flask app
        """
        self.users_collection = db['Users']
        self.groups_collection = db['Groups']
        self.expenses_collection = db['Expenses']

    def get_user_profile(self, username: str) -> Dict[str, Any]:
        """
        Get user profile by username.

        Args:
            username: Username to lookup

        Returns:
            User profile dictionary
        """
        user_data = self.users_collection.find_one(
            {'username': username},
            {'password': 0}  # Exclude password
        )

        if not user_data:
            return {}

        # Convert ObjectId to string and format dates
        user_data['id'] = str(user_data.pop('_id'))
        for date_field in ['dateJoined', 'lastLogin', 'createdAt', 'updatedAt']:
            if user_data.get(date_field):
                user_data[date_field] = user_data[date_field].isoformat()

        return user_data

    def update_user_profile(self, username: str, update_data: Dict[str, Any]) -> bool:
        """
        Update user profile.

        Args:
            username: Username to update
            update_data: Fields to update

        Returns:
            Success boolean
        """
        # Remove sensitive fields from update
        update_data.pop('password', None)
        update_data.pop('email', None)  # Email requires special validation
        update_data.pop('username', None)  # Username cannot be changed

        if not update_data:
            return False

        # Add update timestamp
        update_data['updatedAt'] = datetime.utcnow()

        result = self.users_collection.update_one(
            {'username': username},
            {'$set': update_data}
        )

        return result.modified_count > 0

    def change_password(self, username: str, current_password: str, new_password: str) -> bool:
        """
        Change user password.

        Args:
            username: Username
            current_password: Current password
            new_password: New password

        Returns:
            Success boolean
        """
        user_data = self.users_collection.find_one({'username': username})
        if not user_data:
            return False

        # Verify current password
        if not User.verify_password(current_password, user_data['password']):
            return False

        # Validate new password
        is_valid, _ = validate_password(new_password)
        if not is_valid:
            return False

        # Hash new password
        hashed_password = User.hash_password(new_password)

        # Update password
        result = self.users_collection.update_one(
            {'username': username},
            {
                '$set': {
                    'password': hashed_password,
                    'updatedAt': datetime.utcnow()
                }
            }
        )

        return result.modified_count > 0

    def list_users(self, page: int = 1, per_page: int = 20) -> Dict[str, Any]:
        """
        List users with pagination.

        Args:
            page: Page number (1-indexed)
            per_page: Items per page

        Returns:
            Dictionary with users list and pagination info
        """
        skip = (page - 1) * per_page

        # Query users (exclude sensitive data)
        cursor = self.users_collection.find(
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
            if user_data.get('dateJoined'):
                user_data['dateJoined'] = user_data['dateJoined'].isoformat()
            users.append(user_data)

        # Get total count
        total = self.users_collection.count_documents({})

        return {
            'users': users,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        }

    def search_users(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Search users by username.

        Args:
            query: Search query
            limit: Maximum results

        Returns:
            List of user dictionaries
        """
        if not query or len(query) < 2:
            return []

        # Search for users (case-insensitive, partial match)
        cursor = self.users_collection.find(
            {
                'username': {'$regex': f'^{query}', '$options': 'i'}
            },
            {
                '_id': 1,
                'username': 1
            }
        ).limit(limit)

        users = []
        for user_data in cursor:
            users.append({
                'id': str(user_data['_id']),
                'username': user_data['username']
            })

        return users

    def get_user_stats(self, username: str) -> Dict[str, Any]:
        """
        Get statistics for a user.

        Args:
            username: Username

        Returns:
            Statistics dictionary
        """
        # Count groups user belongs to
        groups_count = self.groups_collection.count_documents({
            'members': username
        })

        # Count expenses where user is involved
        expenses_count = self.expenses_collection.count_documents({
            '$or': [
                {'paidBy': username},
                {'share.member': username}
            ],
            'isDeleted': False
        })

        # Calculate total amounts paid by user
        total_paid_cursor = self.expenses_collection.aggregate([
            {'$match': {'paidBy': username, 'isDeleted': False}},
            {'$group': {'_id': None, 'total': {'$sum': '$amount'}}}
        ])

        total_paid_result = list(total_paid_cursor)
        total_paid = total_paid_result[0]['total'] if total_paid_result else 0

        # Get user's active debts (expenses where they owe money)
        debts_cursor = self.expenses_collection.aggregate([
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
        credits_cursor = self.expenses_collection.aggregate([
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

        return stats