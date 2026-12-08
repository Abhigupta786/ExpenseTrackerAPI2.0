"""
Route blueprints for the Expense Tracker API.
"""

from flask import Blueprint

# Create API v1 blueprint
api_v1 = Blueprint('api_v1', __name__, url_prefix='/api/v1')

# Import route modules after blueprint creation to avoid circular imports
from .auth import auth_bp
from .users import users_bp
from .groups import groups_bp
from .expenses import expenses_bp

# Register sub-blueprints
api_v1.register_blueprint(auth_bp)
api_v1.register_blueprint(users_bp)
api_v1.register_blueprint(groups_bp)
api_v1.register_blueprint(expenses_bp)

__all__ = ['api_v1', 'auth_bp', 'users_bp', 'groups_bp', 'expenses_bp']