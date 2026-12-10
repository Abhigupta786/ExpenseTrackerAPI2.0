"""
Expense routes for the Expense Tracker API.
Handles expense tracking, sharing, and settlement operations.
"""

from flask import Blueprint, request, current_app
from app.models.expense import Expense, ExpenseShare
from app.models.user import User
from app.utils.auth import token_required
from app.utils.response import APIResponse
from bson import ObjectId
import datetime

# Create expenses blueprint
expenses_bp = Blueprint('expenses', __name__, url_prefix='/expenses')

@expenses_bp.route('/', methods=['POST'])
@token_required
def create_expense():
    """
    Create a new expense.

    POST /api/v1/expenses/
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "title": "string",
            "amount": "number",
            "groupName": "string",
            "paidBy": "string",
            "date": "string (optional, ISO format)",
            "description": "string (optional)",
            "shares": [
                {
                    "member": "string",
                    "amount": "number"
                }
            ] (optional - if not provided, will be split equally)
        }

    Returns:
        {
            "success": true,
            "message": "Expense created successfully",
            "data": {
                "expense": {...}
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    try:
        title = request.json.get('title')
        amount = request.json.get('amount')
        group_name = request.json.get('groupName')
        paid_by = request.json.get('paid_by')

        if not all([title, amount, group_name, paid_by]):
            return APIResponse.bad_request("Title, amount, groupName, and paidBy are required")

        # Validate user is a member of the group
        group_data = current_app.groups_collection.find_one({
            'groupName': group_name,
            'members': request.user['username']
        })
        if not group_data:
            return APIResponse.forbidden("You are not a member of this group")

        # Validate paid_by is a member of the group
        if paid_by not in group_data.get('members', []):
            return APIResponse.bad_request("Payer must be a member of the group")

        # Get group members for shares
        members = group_data.get('members', [])

        # Create expense (shares will be set after validation)
        expense = Expense(
            title=title,
            amount=amount,
            group_name=group_name,
            paid_by=paid_by,
            date=request.json.get('date'),
            description=request.json.get('description'),
            shares=None  # Will be set after validation
        )

        # Validate expense (without shares for now)
        is_valid, validation_msg = expense.validate()
        if not is_valid:
            return APIResponse.validation_error([validation_msg])

        # Create equal shares if not provided
        if not request.json.get('shares'):
            expense.shares = expense.create_equal_shares(members)
        else:
            # Convert incoming dictionaries into ExpenseShare objects
            try:
                expense.shares = [
                    ExpenseShare(
                        member=share['member'],
                        amount=float(share['amount'])
                    )
                    for share in request.json['shares']
                ]
            except (TypeError, KeyError, ValueError) as e:
                return APIResponse.bad_request(
                    f"Invalid share data: {str(e)}"
                )

        # Validate again with shares
        is_valid, validation_msg = expense.validate()
        if not is_valid:
            return APIResponse.validation_error([validation_msg])

        # Convert to dict and insert
        expense_dict = expense.to_dict()
        result = current_app.expenses_collection.insert_one(expense_dict)

        # Store ObjectId on expense object
        expense._id = result.inserted_id

        return APIResponse.success({'expense': expense.to_api_response()}, "Expense created successfully", 201)

    except Exception as e:
        current_app.logger.error(f"Create expense error: {e}")
        return APIResponse.server_error(f"Failed to create expense: {str(e)}")
    

@expenses_bp.route('/my-expenses', methods=['GET'])
@token_required
def get_my_expenses():
    """
    Get all non-deleted expenses belonging to groups
    in which the authenticated user is a member.

    GET /api/v1/expenses/my-expenses
    Headers:
        Authorization: Bearer <access_token>
    """
    try:
        username = request.user['username']

        # Find all groups the current user belongs to
        user_groups = current_app.groups_collection.find(
            {'members': username},
            {'groupName': 1}
        )

        group_names = [
            group['groupName']
            for group in user_groups
            if group.get('groupName')
        ]

        # Return an empty list if the user has no groups
        if not group_names:
            return APIResponse.success(
                {'expenses': []},
                "My expenses retrieved successfully"
            )

        # Fetch expenses from the user's groups
        cursor = current_app.expenses_collection.find({
            'groupName': {'$in': group_names},
            'isDeleted': {'$ne': True}
        }).sort('date', -1)

        expenses = [
            Expense.from_dict(expense_data).to_api_response()
            for expense_data in cursor
        ]

        return APIResponse.success(
            {'expenses': expenses},
            "My expenses retrieved successfully"
        )

    except Exception as e:
        current_app.logger.error(f"Get my expenses error: {e}")
        return APIResponse.server_error(
            "Failed to retrieve your expenses"
        )


@expenses_bp.route('/', methods=['GET'])
@token_required
def get_expenses():
    """
    Get all expenses for a group.

    GET /api/v1/expenses/?groupName=<group_name>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Expenses retrieved",
            "data": {
                "expenses": [...]
            }
        }
    """
    try:
        group_name = request.args.get('groupName')
        if not group_name:
            return APIResponse.bad_request("groupName is required")

        # Validate user is a member of the group
        group_data = current_app.groups_collection.find_one({
            'groupName': group_name,
            'members': request.user['username']
        })
        if not group_data:
            return APIResponse.forbidden("You are not a member of this group")

        # Get expenses for the group
        cursor = current_app.expenses_collection.find({
            'groupName': group_name,
            'isDeleted': False
        }).sort('date', -1)

        expenses = []
        for expense_data in cursor:
            expense = Expense.from_dict(expense_data)
            expenses.append(expense.to_api_response())

        return APIResponse.success({'expenses': expenses}, "Expenses retrieved")

    except Exception as e:
        current_app.logger.error(f"Get expenses error: {e}")
        return APIResponse.server_error(f"Failed to retrieve expenses: {str(e)}")

@expenses_bp.route('/<expense_id>', methods=['GET'])
@token_required
def get_expense(expense_id):
    """
    Get expense details.

    GET /api/v1/expenses/<expense_id>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Expense retrieved",
            "data": {
                "expense": {...}
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return APIResponse.bad_request("Invalid expense ID")

        # Get expense
        expense_data = current_app.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return APIResponse.not_found("Expense not found")

        # Validate user is a member of the group
        group_name = expense_data.get('groupName')
        group_data = current_app.groups_collection.find_one({
            'groupName': group_name,
            'members': request.user['username']
        })
        if not group_data:
            return APIResponse.forbidden("You are not a member of this group")

        expense = Expense.from_dict(expense_data)

        return APIResponse.success({'expense': expense.to_api_response()}, "Expense retrieved")

    except Exception as e:
        current_app.logger.error(f"Get expense error: {e}")
        return APIResponse.server_error(f"Failed to retrieve expense: {str(e)}")

@expenses_bp.route('/<expense_id>', methods=['PUT'])
@token_required
def update_expense(expense_id):
    """
    Update expense details.

    PUT /api/v1/expenses/<expense_id>
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "title": "string" (optional),
            "amount": "number" (optional),
            "description": "string" (optional),
            "isPaid": "boolean" (optional)
        }

    Returns:
        {
            "success": true,
            "message": "Expense updated successfully",
            "data": {
                "expense": {...}
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    try:
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return APIResponse.bad_request("Invalid expense ID")

        # Get expense
        expense_data = current_app.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return APIResponse.not_found("Expense not found")

        # Validate user is the payer or a member of the group
        group_name = expense_data.get('groupName')
        username = request.user['username']
        group_data = current_app.groups_collection.find_one({
            'groupName': group_name,
            'members': username
        })
        if not group_data:
            return APIResponse.forbidden("You are not a member of this group")

        # Check if user is the payer
        paid_by = expense_data.get('paidBy')
        if paid_by != username:
            return APIResponse.forbidden("Only the person who paid can update this expense")

        # Update expense
        update_data = {}
        if 'title' in request.json:
            update_data['title'] = request.json['title']
        if 'amount' in request.json:
            update_data['amount'] = request.json['amount']
        if 'description' in request.json:
            update_data['description'] = request.json['description']
        if 'isPaid' in request.json:
            update_data['isPaid'] = request.json['isPaid']

        if not update_data:
            return APIResponse.bad_request("No valid fields to update")

        update_data['updatedAt'] = datetime.datetime.utcnow()

        result = current_app.expenses_collection.update_one(
            {'_id': ObjectId(expense_id)},
            {'$set': update_data}
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to update expense")

        # Get updated expense
        updated_expense_data = current_app.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })

        expense = Expense.from_dict(updated_expense_data)

        return APIResponse.success({'expense': expense.to_api_response()}, "Expense updated successfully")

    except Exception as e:
        current_app.logger.error(f"Update expense error: {e}")
        return APIResponse.server_error(f"Failed to update expense: {str(e)}")

@expenses_bp.route('/<expense_id>', methods=['DELETE'])
@token_required
def delete_expense(expense_id):
    """
    Soft delete an expense (only the payer can delete).

    DELETE /api/v1/expenses/<expense_id>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Expense deleted successfully"
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return APIResponse.bad_request("Invalid expense ID")

        # Get expense
        expense_data = current_app.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return APIResponse.not_found("Expense not found")

        # Validate user is the payer
        username = request.user['username']
        paid_by = expense_data.get('paidBy')
        if paid_by != username:
            return APIResponse.forbidden("Only the person who paid can delete this expense")

        # Soft delete expense
        result = current_app.expenses_collection.update_one(
            {'_id': ObjectId(expense_id)},
            {'$set': {'isDeleted': True, 'updatedAt': datetime.datetime.utcnow()}}
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to delete expense")

        return APIResponse.success(message="Expense deleted successfully")

    except Exception as e:
        current_app.logger.error(f"Delete expense error: {e}")
        return APIResponse.server_error(f"Failed to delete expense: {str(e)}")

@expenses_bp.route('/<expense_id>/settle', methods=['POST'])
@token_required
def settle_expense(expense_id):
    """
    Mark expense as settled.

    POST /api/v1/expenses/<expense_id>/settle
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Expense settled successfully",
            "data": {
                "expense": {...}
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return APIResponse.bad_request("Invalid expense ID")

        # Get expense
        expense_data = current_app.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return APIResponse.not_found("Expense not found")

        # Validate user is the payer
        username = request.user['username']
        paid_by = expense_data.get('paidBy')
        if paid_by != username:
            return APIResponse.forbidden("Only the person who paid can settle this expense")

        # Check if already settled
        if expense_data.get('isPaid'):
            return APIResponse.bad_request("Expense is already settled")

        # Update expense
        result = current_app.expenses_collection.update_one(
            {'_id': ObjectId(expense_id)},
            {'$set': {'isPaid': True, 'updatedAt': datetime.datetime.utcnow()}}
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to settle expense")

        # Get updated expense
        updated_expense_data = current_app.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })

        expense = Expense.from_dict(updated_expense_data)

        return APIResponse.success({'expense': expense.to_api_response()}, "Expense settled successfully")

    except Exception as e:
        current_app.logger.error(f"Settle expense error: {e}")
        return APIResponse.server_error(f"Failed to settle expense: {str(e)}")

@expenses_bp.route('/<expense_id>/restore', methods=['POST'])
@token_required
def restore_expense(expense_id):
    """
    Restore a soft-deleted expense (only the payer can restore).

    POST /api/v1/expenses/<expense_id>/restore
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Expense restored successfully",
            "data": {
                "expense": {...}
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return APIResponse.bad_request("Invalid expense ID")

        # Get expense
        expense_data = current_app.expenses_collection.find_one({'_id': ObjectId(expense_id)})
        if not expense_data:
            return APIResponse.not_found("Expense not found")

        # Check if already restored
        if not expense_data.get('isDeleted'):
            return APIResponse.bad_request("Expense is not deleted")

        # Validate user is the payer
        username = request.user['username']
        paid_by = expense_data.get('paidBy')
        if paid_by != username:
            return APIResponse.forbidden("Only the person who paid can restore this expense")

        # Restore expense
        result = current_app.expenses_collection.update_one(
            {'_id': ObjectId(expense_id)},
            {'$set': {'isDeleted': False, 'updatedAt': datetime.datetime.utcnow()}}
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to restore expense")

        # Get updated expense
        updated_expense_data = current_app.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })

        expense = Expense.from_dict(updated_expense_data)

        return APIResponse.success({'expense': expense.to_api_response()}, "Expense restored successfully")

    except Exception as e:
        current_app.logger.error(f"Restore expense error: {e}")
        return APIResponse.server_error(f"Failed to restore expense: {str(e)}")

@expenses_bp.route('/settled', methods=['GET'])
@token_required
def get_settled_expenses():
    """
    Get settled expenses for a group.

    GET /api/v1/expenses/settled?groupName=<group_name>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Settled expenses retrieved",
            "data": {
                "expenses": [...]
            }
        }
    """
    try:
        group_name = request.args.get('groupName')
        if not group_name:
            return APIResponse.bad_request("groupName is required")

        # Validate user is a member of the group
        group_data = current_app.groups_collection.find_one({
            'groupName': group_name,
            'members': request.user['username']
        })
        if not group_data:
            return APIResponse.forbidden("You are not a member of this group")

        # Get settled expenses for the group
        cursor = current_app.expenses_collection.find({
            'groupName': group_name,
            'isPaid': True,
            'isDeleted': False
        }).sort('date', -1)

        expenses = []
        for expense_data in cursor:
            expense = Expense.from_dict(expense_data)
            expenses.append(expense.to_api_response())

        return APIResponse.success({'expenses': expenses}, "Settled expenses retrieved")

    except Exception as e:
        current_app.logger.error(f"Get settled expenses error: {e}")
        return APIResponse.server_error(f"Failed to retrieve settled expenses: {str(e)}")

@expenses_bp.route('/deleted', methods=['GET'])
@token_required
def get_deleted_expenses():
    """
    Get deleted expenses for a group (only payer can see).

    GET /api/v1/expenses/deleted?groupName=<group_name>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Deleted expenses retrieved",
            "data": {
                "expenses": [...]
            }
        }
    """
    try:
        group_name = request.args.get('groupName')
        if not group_name:
            return APIResponse.bad_request("groupName is required")

        # Validate user is a member of the group
        group_data = current_app.groups_collection.find_one({
            'groupName': group_name,
            'members': request.user['username']
        })
        if not group_data:
            return APIResponse.forbidden("You are not a member of this group")

        # Get deleted expenses for the group (only payer can see)
        cursor = current_app.expenses_collection.find({
            'groupName': group_name,
            'isDeleted': True
        }).sort('date', -1)

        expenses = []
        for expense_data in cursor:
            # Check if current user is the payer
            if expense_data.get('paidBy') != request.user['username']:
                continue

            expense = Expense.from_dict(expense_data)
            expenses.append(expense.to_api_response())

        return APIResponse.success({'expenses': expenses}, "Deleted expenses retrieved")

    except Exception as e:
        current_app.logger.error(f"Get deleted expenses error: {e}")
        return APIResponse.server_error(f"Failed to retrieve deleted expenses: {str(e)}")