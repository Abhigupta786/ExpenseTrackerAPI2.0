"""
Expense service.
Handles business logic for expense operations.
"""

from datetime import datetime
from typing import Dict, Any, List, Optional
from bson import ObjectId

from app.models.expense import Expense, ExpenseShare
from app.models.group import Group
from app.models.user import User
from app.utils.validators import validate_password, validate_username, validate_email


class ExpenseService:
    """Service for expense operations."""

    def __init__(self, db):
        """
        Initialize expense service.

        Args:
            db: Database instance from Flask app
        """
        self.expenses_collection = db['Expenses']
        self.groups_collection = db['Groups']
        self.users_collection = db['Users']

    def create_expense(self, expense_data: Dict[str, Any], username: str) -> Dict[str, Any]:
        """
        Create a new expense.

        Args:
            expense_data: Expense data
            username: Current user username

        Returns:
            Created expense dictionary
        """
        title = expense_data.get('title')
        amount = expense_data.get('amount')
        group_name = expense_data.get('groupName')
        paid_by = expense_data.get('paidBy')

        # Validate required fields
        if not all([title, amount, group_name, paid_by]):
            return {"error": "Title, amount, groupName, and paidBy are required"}

        # Validate user is a member of the group
        group_data = self.groups_collection.find_one({
            'groupName': group_name,
            'members': username
        })
        if not group_data:
            return {"error": "You are not a member of this group"}

        # Validate paid_by is a member of the group
        if paid_by not in group_data.get('members', []):
            return {"error": "Payer must be a member of the group"}

        # Get group members for shares
        members = group_data.get('members', [])

        # Create expense
        expense = Expense(
            title=title,
            amount=amount,
            group_name=group_name,
            paid_by=paid_by,
            date=expense_data.get('date'),
            description=expense_data.get('description'),
            shares=expense_data.get('shares') if expense_data.get('shares') else None
        )

        # Validate expense
        is_valid, validation_msg = expense.validate()
        if not is_valid:
            return {"error": validation_msg}

        # Create equal shares if not provided
        if not expense_data.get('shares'):
            expense.shares = expense.create_equal_shares(members)

        # Convert to dict and insert
        expense_dict = expense.to_dict()
        result = self.expenses_collection.insert_one(expense_dict)

        # Store ObjectId on expense object
        expense._id = result.inserted_id

        return expense.to_api_response()

    def get_expenses(self, group_name: str, username: str) -> List[Dict[str, Any]]:
        """
        Get all expenses for a group.

        Args:
            group_name: Group name
            username: Current user username

        Returns:
            List of expense API responses
        """
        # Validate user is a member of the group
        group_data = self.groups_collection.find_one({
            'groupName': group_name,
            'members': username
        })
        if not group_data:
            return []

        # Get expenses for the group
        cursor = self.expenses_collection.find({
            'groupName': group_name,
            'isDeleted': False
        }).sort('date', -1)

        expenses = []
        for expense_data in cursor:
            expense = Expense.from_dict(expense_data)
            expenses.append(expense.to_api_response())

        return expenses

    def get_expense(self, expense_id: str, username: str) -> Dict[str, Any]:
        """
        Get expense details.

        Args:
            expense_id: Expense ID
            username: Current user username

        Returns:
            Expense API response or error dictionary
        """
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return {"error": "Invalid expense ID"}

        # Get expense
        expense_data = self.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return {"error": "Expense not found"}

        # Validate user is a member of the group
        group_name = expense_data.get('groupName')
        group_data = self.groups_collection.find_one({
            'groupName': group_name,
            'members': username
        })
        if not group_data:
            return {"error": "You are not a member of this group"}

        expense = Expense.from_dict(expense_data)
        return expense.to_api_response()

    def update_expense(self, expense_id: str, update_data: Dict[str, Any], username: str) -> Dict[str, Any]:
        """
        Update expense details.

        Args:
            expense_id: Expense ID
            update_data: Fields to update
            username: Current user username

        Returns:
            Updated expense API response or error dictionary
        """
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return {"error": "Invalid expense ID"}

        # Get expense
        expense_data = self.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return {"error": "Expense not found"}

        # Validate user is the payer or a member of the group
        group_name = expense_data.get('groupName')
        group_data = self.groups_collection.find_one({
            'groupName': group_name,
            'members': username
        })
        if not group_data:
            return {"error": "You are not a member of this group"}

        # Check if user is the payer
        paid_by = expense_data.get('paidBy')
        if paid_by != username:
            return {"error": "Only the person who paid can update this expense"}

        # Update expense
        update_fields = {}
        if 'title' in update_data:
            update_fields['title'] = update_data['title']
        if 'amount' in update_data:
            update_fields['amount'] = update_data['amount']
        if 'description' in update_data:
            update_fields['description'] = update_data['description']
        if 'isPaid' in update_data:
            update_fields['isPaid'] = update_data['isPaid']

        if not update_fields:
            return {"error": "No valid fields to update"}

        update_fields['updatedAt'] = datetime.datetime.utcnow()

        result = self.expenses_collection.update_one(
            {'_id': ObjectId(expense_id)},
            {'$set': update_fields}
        )

        if result.modified_count == 0:
            return {"error": "Failed to update expense"}

        # Get updated expense
        updated_expense_data = self.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })

        expense = Expense.from_dict(updated_expense_data)
        return expense.to_api_response()

    def delete_expense(self, expense_id: str, username: str) -> tuple[bool, str]:
        """
        Delete an expense (only the payer can delete).

        Args:
            expense_id: Expense ID
            username: Current user username

        Returns:
            (success, message)
        """
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return False, "Invalid expense ID"

        # Get expense
        expense_data = self.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return False, "Expense not found"

        # Validate user is the payer
        paid_by = expense_data.get('paidBy')
        if paid_by != username:
            return False, "Only the person who paid can delete this expense"

        # Soft delete expense
        result = self.expenses_collection.update_one(
            {'_id': ObjectId(expense_id)},
            {'$set': {'isDeleted': True, 'updatedAt': datetime.datetime.utcnow()}}
        )

        if result.modified_count == 0:
            return False, "Failed to delete expense"

        return True, "Expense deleted successfully"

    def settle_expense(self, expense_id: str, username: str) -> Dict[str, Any]:
        """
        Mark expense as settled.

        Args:
            expense_id: Expense ID
            username: Current user username

        Returns:
            Updated expense API response or error dictionary
        """
        # Validate ObjectId
        if not ObjectId.is_valid(expense_id):
            return {"error": "Invalid expense ID"}

        # Get expense
        expense_data = self.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })
        if not expense_data:
            return {"error": "Expense not found"}

        # Validate user is the payer
        paid_by = expense_data.get('paidBy')
        if paid_by != username:
            return {"error": "Only the person who paid can settle this expense"}

        # Check if already settled
        if expense_data.get('isPaid'):
            return {"error": "Expense is already settled"}

        # Update expense
        result = self.expenses_collection.update_one(
            {'_id': ObjectId(expense_id)},
            {'$set': {'isPaid': True, 'updatedAt': datetime.datetime.utcnow()}}
        )

        if result.modified_count == 0:
            return {"error": "Failed to settle expense"}

        # Get updated expense
        updated_expense_data = self.expenses_collection.find_one({
            '_id': ObjectId(expense_id),
            'isDeleted': False
        })

        expense = Expense.from_dict(updated_expense_data)
        return expense.to_api_response()

    def get_user_expenses(self, username: str) -> List[Dict[str, Any]]:
        """
        Get all expenses where user is involved.

        Args:
            username: Current user username

        Returns:
            List of expense API responses
        """
        # Get expenses where user is the payer
        payer_cursor = self.expenses_collection.find({
            'paidBy': username,
            'isDeleted': False
        }).sort('date', -1)

        # Get expenses where user is a share member
        share_cursor = self.expenses_collection.find({
            'share.member': username,
            'isDeleted': False
        }).sort('date', -1)

        # Combine all expenses
        expenses_dict = {}
        for expense_data in payer_cursor:
            expense = Expense.from_dict(expense_data)
            expenses_dict[str(expense._id)] = expense.to_api_response()

        for expense_data in share_cursor:
            expense = Expense.from_dict(expense_data)
            expenses_dict[str(expense._id)] = expense.to_api_response()

        return list(expenses_dict.values())