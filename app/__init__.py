"""
Flask application factory.
"""

from flask import Flask
from flask_cors import CORS
from pymongo import MongoClient
from pymongo.server_api import ServerApi

# Import extensions
from app.extensions import limiter

# Import config
from .config import config


def create_app(config_name='default'):
    """
    Create and configure Flask application.

    Args:
        config_name: Configuration to use (development, production, testing)

    Returns:
        Configured Flask application instance
    """
    app = Flask(__name__)

    # Load configuration
    app.config.from_object(config)

    # Configure CORS
    CORS(app,
         origins=config.CORS_ORIGINS,
         methods=['GET', 'POST', 'PUT', 'DELETE'],
         allow_headers=['Content-Type', 'Authorization'],
         expose_headers=['Content-Range', 'X-Content-Range'],
         supports_credentials=True,
         max_age=3600)

    # Initialize extensions
    limiter.init_app(app)

    # Initialize MongoDB connection
    init_db(app)

    # Register blueprints
    register_blueprints(app)

    # Register error handlers
    register_error_handlers(app)

    # Setup logging
    setup_logging(app)

    return app


def init_db(app):
    """Initialize MongoDB connection and store in app context."""
    client = MongoClient(config.MONGODB_URI, server_api=ServerApi('1'))
    app.db = client['Expense-tracker']

    # Store collections for easy access
    app.users_collection = app.db['Users']
    app.expenses_collection = app.db['Expenses']
    app.groups_collection = app.db['Groups']
    app.login_attempts_collection = app.db['LoginAttempts']
    app.refresh_tokens_collection = app.db['RefreshTokens']
    app.blacklisted_tokens_collection = app.db['BlacklistedTokens']

    # Create indexes on first run
    with app.app_context():
        create_indexes(app)


def register_blueprints(app):
    """Register all application blueprints."""
    from app.routes.auth import auth_bp
    from app.routes.users import users_bp
    from app.routes.groups import groups_bp
    from app.routes.expenses import expenses_bp

    # Register blueprints with API versioning
    app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')
    app.register_blueprint(users_bp, url_prefix='/api/v1/users')
    app.register_blueprint(groups_bp, url_prefix='/api/v1/groups')
    app.register_blueprint(expenses_bp, url_prefix='/api/v1/expenses')


def register_error_handlers(app):
    """Register global error handlers."""
    from app.middleware.error_handler import (
        handle_404,
        handle_500,
        handle_validation_error,
        handle_generic_exception
    )

    app.register_error_handler(404, handle_404)
    app.register_error_handler(500, handle_500)
    app.register_error_handler(422, handle_validation_error)
    app.register_error_handler(Exception, handle_generic_exception)


def setup_logging(app):
    """Configure application logging."""
    if not app.debug:
        import logging
        from logging.handlers import RotatingFileHandler
        import os

        if not os.path.exists('logs'):
            os.mkdir('logs')

        file_handler = RotatingFileHandler(
            'logs/expense_tracker.log',
            maxBytes=10240000,
            backupCount=10
        )
        file_handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
        ))
        file_handler.setLevel(logging.INFO)
        app.logger.addHandler(file_handler)

        app.logger.setLevel(logging.INFO)
        app.logger.info('Expense Tracker startup')


def create_indexes(app):
    """Create database indexes for performance."""
    # Users collection
    app.users_collection.create_index([('username', 1)], unique=True, name='username_unique')
    app.users_collection.create_index([('email', 1)], unique=True, name='email_unique')

    # Groups collection
    app.groups_collection.create_index([('groupName', 1)], unique=True, name='group_name_unique')
    app.groups_collection.create_index([('members', 1)], name='members_index')
    app.groups_collection.create_index([('owner', 1)], name='owner_index')

    # Expenses collection
    app.expenses_collection.create_index([('groupName', 1)], name='group_name_index')
    app.expenses_collection.create_index([('paidBy', 1)], name='paid_by_index')
    app.expenses_collection.create_index([('date', -1)], name='date_desc')
    app.expenses_collection.create_index([
        ('groupName', 1),
        ('date', -1),
        ('isDeleted', 1)
    ], name='group_expenses_composite')
    app.expenses_collection.create_index([
        ('paidBy', 1),
        ('date', -1),
        ('isDeleted', 1)
    ], name='user_expenses_composite')

    # Login attempts collection
    app.login_attempts_collection.create_index([('username', 1)], name='username_index')
    app.login_attempts_collection.create_index([('last_attempt', 1)], expireAfterSeconds=3600, name='login_attempts_ttl')

    # Refresh tokens collection
    app.refresh_tokens_collection.create_index([('user_id', 1)], name='user_id_index')
    app.refresh_tokens_collection.create_index([('expires_at', 1)], expireAfterSeconds=0, name='refresh_tokens_ttl')

    # Blacklisted tokens collection
    app.blacklisted_tokens_collection.create_index([('token', 1)], name='token_index')
    app.blacklisted_tokens_collection.create_index([('blacklisted_at', 1)], expireAfterSeconds=86400, name='blacklisted_tokens_ttl')