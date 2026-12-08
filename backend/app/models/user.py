"""
User model and validation.
"""

from datetime import datetime
from bson import ObjectId
from typing import Optional, Dict, Any
import bcrypt

from app.utils.validators import validate_username, validate_email, validate_password


class User:
    """User model for authentication and profile management."""

    def __init__(
        self,
        username: str,
        email: str,
        password: str,
        role: str = 'user',
        date_joined: Optional[datetime] = None,
        group_id: Optional[str] = None,
        last_login: Optional[datetime] = None,
        _skip_hash: bool = False
    ):
        """
        Initialize a new User instance.

        Args:
            username: Unique username
            email: User email address
            password: Plain text password (will be hashed) or already hashed password if _skip_hash=True
            role: User role (default: 'user')
            date_joined: Date user joined (default: current datetime)
            group_id: ID of user's primary group (optional)
            last_login: Last login timestamp (optional)
            _skip_hash: Internal flag to skip password hashing (used when loading from DB)
        """
        self.username = username
        self.email = email
        if _skip_hash:
            # Password is already hashed (e.g., when loading from DB)
            self._password = password
        else:
            # Hash the plain text password
            self.password = password
        self.role = role
        self.date_joined = date_joined or datetime.utcnow()
        self.group_id = group_id
        self.last_login = last_login
        self.created_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    @property
    def password(self):
        """Get hashed password."""
        return self._password

    @password.setter
    def password(self, plain_password: str):
        """Hash and set password."""
        self._password = self.hash_password(plain_password)

    @staticmethod
    def hash_password(plain_password: str) -> str:
        """
        Hash a plain text password.

        Args:
            plain_password: Plain text password

        Returns:
            Hashed password
        """
        hashed_password = bcrypt.hashpw(
            plain_password.encode('utf-8'),
            bcrypt.gensalt()
        )
        return hashed_password.decode('utf-8')

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """
        Verify a plain text password against a hash.

        Args:
            plain_password: Plain text password to verify
            hashed_password: Hashed password to compare against

        Returns:
            True if passwords match, False otherwise
        """
        try:
            return bcrypt.checkpw(
                plain_password.encode('utf-8'),
                hashed_password.encode('utf-8')
                if isinstance(hashed_password, str)
                else hashed_password
            )
        except (TypeError, ValueError):
            return False
        
    def validate(self) -> tuple[bool, str]:
        """
        Validate user data.

        Returns:
            (is_valid, error_message)
        """
        # Validate username
        is_valid_username, username_msg = validate_username(self.username)
        if not is_valid_username:
            return False, f"Invalid username: {username_msg}"

        # Validate email
        if not validate_email(self.email):
            return False, "Invalid email format"

        # For new user creation, we need to validate the plain text password
        # For existing users (loading from DB), we skip password strength validation
        # as the password is already securely stored
        if hasattr(self, '_plain_password_for_validation'):
            # Validate the plain text password that was set for validation
            is_valid_password, password_msg = validate_password(self._plain_password_for_validation)
            if not is_valid_password:
                return False, f"Invalid password: {password_msg}"
        # Only validate password strength for newly created users (not loaded from DB)
        # We can tell if it's a new user if _password is not set or if we have a plain password marker
        elif not hasattr(self, '_skip_hash_validation') and hasattr(self, '_password') and not self._password.startswith('$2b$'):
            # This is a plain text password that needs validation (new user creation)
            is_valid_password, password_msg = validate_password(self._password)
            if not is_valid_password:
                return False, f"Invalid password: {password_msg}"

        # Validate role
        valid_roles = ['user', 'admin']
        if self.role not in valid_roles:
            return False, f"Invalid role. Must be one of: {', '.join(valid_roles)}"

        return True, "Valid"

    def to_dict(self, include_password: bool = False) -> Dict[str, Any]:
        """
        Convert user to dictionary for MongoDB storage.

        Args:
            include_password: Whether to include password in output

        Returns:
            Dictionary representation
        """
        data = {
            'username': self.username,
            'email': self.email,
            'role': self.role,
            'dateJoined': self.date_joined,
            'groupId': self.group_id,
            'lastLogin': self.last_login,
            'createdAt': self.created_at,
            'updatedAt': self.updated_at
        }

        if include_password:
            data['password'] = self._password

        return data

    def to_api_response(self) -> Dict[str, Any]:
        """
        Convert user to API response format.

        Returns:
            API response dictionary
        """
        return {
            'id': str(self._id) if hasattr(self, '_id') else None,
            'username': self.username,
            'email': self.email,
            'role': self.role,
            'dateJoined': self.date_joined.isoformat() if self.date_joined else None,
            'groupId': self.group_id,
            'lastLogin': self.last_login.isoformat() if self.last_login else None
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'User':
        """
        Create User instance from MongoDB document.

        Args:
            data: MongoDB document dictionary

        Returns:
            User instance
        """
        user = cls(
            username=data.get('username'),
            email=data.get('email'),
            password='',  # Temporary placeholder, will be set below
            role=data.get('role', 'user'),
            date_joined=data.get('dateJoined'),
            group_id=data.get('groupId'),
            last_login=data.get('lastLogin'),
            _skip_hash=True  # Skip hashing as password is already hashed from DB
        )

        # Set the password directly to avoid double hashing
        user._password = data.get('password', '')

        # Store MongoDB ObjectId
        if '_id' in data:
            user._id = data['_id']

        # Store other fields
        user.created_at = data.get('createdAt', datetime.utcnow())
        user.updated_at = data.get('updatedAt', datetime.utcnow())

        return user

    @classmethod
    def create_from_registration(
        cls,
        username: str,
        email: str,
        password: str
    ) -> 'User':
        """
        Create a new user from registration data.

        Args:
            username: Username
            email: Email address
            password: Plain text password

        Returns:
            New User instance
        """
        return cls(
            username=username,
            email=email,
            password=password,
            role='user',
            date_joined=datetime.utcnow()
        )
