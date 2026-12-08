import re
import uuid
from bson import ObjectId
from bson.errors import InvalidId

def validate_password(password):
    """
    Validate password strength.

    Password must be:
    - At least 8 characters
    - Contains uppercase and lowercase
    - Contains numbers
    - Contains special characters

    Returns: (is_valid, message)
    """
    if len(password) < 8:
        return False, "Password must be at least 8 characters"
    if not re.search(r'[A-Z]', password):
        return False, "Password must contain at least one uppercase letter"
    if not re.search(r'[a-z]', password):
        return False, "Password must contain at least one lowercase letter"
    if not re.search(r'\d', password):
        return False, "Password must contain at least one number"
    if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
        return False, "Password must contain at least one special character"
    return True, "Valid password"

def sanitize_mongo_input(data):
    """
    Remove $ and . from keys to prevent NoSQL injection.

    Args:
        data: Input data (dict or list)

    Returns:
        Sanitized data
    """
    if isinstance(data, dict):
        return {k.replace('$', '').replace('.', ''): sanitize_mongo_input(v)
                for k, v in data.items()}
    elif isinstance(data, list):
        return [sanitize_mongo_input(item) for item in data]
    return data

def validate_object_id(object_id):
    """
    Validate if a string is a valid MongoDB ObjectId.

    Args:
        object_id: String to validate

    Returns:
        True if valid, False otherwise
    """
    try:
        ObjectId(object_id)
        return True
    except (InvalidId, TypeError):
        return False

def validate_email(email):
    """
    Validate email format.

    Args:
        email: Email string

    Returns:
        True if valid, False otherwise
    """
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))

def validate_amount(amount):
    """
    Validate expense amount.

    Args:
        amount: Amount (int, float, or string)

    Returns:
        True if valid, False otherwise
    """
    try:
        amount = float(amount)
        return amount > 0
    except (ValueError, TypeError):
        return False

def validate_username(username):
    """
    Validate username.

    Rules:
    - 3 to 30 characters
    - Can contain letters, numbers, underscores, and hyphens
    - Must start with a letter

    Args:
        username: Username string

    Returns:
        (is_valid, message)
    """
    if len(username) < 3:
        return False, "Username must be at least 3 characters"
    if len(username) > 30:
        return False, "Username cannot exceed 30 characters"
    if not re.match(r'^[a-zA-Z][a-zA-Z0-9_-]*$', username):
        return False, "Username can only contain letters, numbers, underscores, and hyphens. Must start with a letter."
    return True, "Valid username"

def validate_group_name(group_name):
    """
    Validate group name.

    Args:
        group_name: Group name string

    Returns:
        (is_valid, message)
    """
    if len(group_name) < 3:
        return False, "Group name must be at least 3 characters"
    if len(group_name) > 50:
        return False, "Group name cannot exceed 50 characters"
    if not re.match(r'^[a-zA-Z0-9\s_-]+$', group_name):
        return False, "Group name can only contain letters, numbers, spaces, underscores, and hyphens"
    return True, "Valid group name"
