"""
Expense model for tracking shared expenses.
"""

from datetime import datetime
from typing import List, Dict, Any, Optional
from decimal import Decimal


class ExpenseShare:
    """Represents a single share of an expense."""

    def __init__(self, member: str, amount: float):
        """
        Initialize an expense share.

        Args:
            member: Username of member sharing the expense
            amount: Amount owed by this member
        """
        self.member = member
        self.amount = round(amount, 2)  # Round to 2 decimal places

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            'member': self.member,
            'amount': self.amount
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ExpenseShare':
        """Create from dictionary."""
        return cls(
            member=data.get('member'),
            amount=data.get('amount', 0.0)
        )


class Expense:
    """Expense model for tracking shared expenses."""

    def __init__(
        self,
        title: str,
        amount: float,
        group_name: str,
        paid_by: str,
        date: Optional[datetime] = None,
        shares: Optional[List[ExpenseShare]] = None,
        description: Optional[str] = None,
        is_deleted: bool = False,
        is_paid: bool = False
    ):
        """
        Initialize a new Expense.

        Args:
            title: Expense title/description
            amount: Total expense amount
            group_name: Name of the group
            paid_by: Username of person who paid
            date: Date of expense (default: current datetime)
            shares: List of expense shares (default: equally divided)
            description: Additional description (optional)
            is_deleted: Whether expense is deleted (soft delete)
            is_paid: Whether expense has been paid/settled
        """
        self.title = title
        self.amount = round(amount, 2)
        self.group_name = group_name
        self.paid_by = paid_by
        self.date = date or datetime.utcnow()
        self.shares = shares or []
        self.description = description
        self.is_deleted = is_deleted
        self.is_paid = is_paid
        self.created_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def validate(self) -> tuple[bool, str]:
        """
        Validate expense data.

        Returns:
            (is_valid, error_message)
        """
        # Validate title
        if not self.title or len(self.title.strip()) < 3:
            return False, "Title must be at least 3 characters"

        if len(self.title) > 200:
            return False, "Title cannot exceed 200 characters"

        # Validate amount
        if self.amount <= 0:
            return False, "Amount must be greater than 0"

        if self.amount > 1000000:  # Reasonable upper limit
            return False, "Amount exceeds maximum allowed"

        # Validate group
        if not self.group_name or len(self.group_name.strip()) < 2:
            return False, "Group name is required"

        # Validate paid_by
        if not self.paid_by or len(self.paid_by.strip()) < 2:
            return False, "Payer username is required"

        # Validate shares
        if self.shares:
            # Check total matches expense amount
            total_shares = sum(share.amount for share in self.shares)
            if abs(total_shares - self.amount) > 0.01:  # Allow small rounding differences
                return False, f"Share total ({total_shares}) doesn't match expense amount ({self.amount})"

            # Check for duplicate members (case-insensitive)
            members_lower = [share.member.lower() for share in self.shares]
            if len(members_lower) != len(set(members_lower)):
                return False, "Duplicate members in shares"

            # Check for negative shares
            if any(share.amount < 0 for share in self.shares):
                return False, "Share amounts cannot be negative"

        return True, "Valid"

    def create_equal_shares(self, members: List[str]) -> List[ExpenseShare]:
        """
        Create equal shares for all group members.

        Args:
            members: List of member usernames

        Returns:
            List of ExpenseShare objects
        """
        if not members:
            return []

        # Use integer cents arithmetic to avoid floating point precision issues
        total_cents = int(round(self.amount * 100))  # Convert to cents
        share_cents = total_cents // len(members)  # Base share in cents
        remaining_cents = total_cents % len(members)  # Remainder cents

        shares = []
        for i, member in enumerate(members):
            # Distribute remainder cents to first few members
            amount_cents = share_cents + (1 if i < remaining_cents else 0)
            amount = round(amount_cents / 100, 2)  # Convert back to dollars
            shares.append(ExpenseShare(member=member, amount=amount))

        return shares

    def get_share_for_member(self, username: str) -> Optional[ExpenseShare]:
        """
        Get share amount for a specific member.

        Args:
            username: Username to look up

        Returns:
            ExpenseShare or None if not found
        """
        for share in self.shares:
            if share.member == username:
                return share
        return None

    def get_total_owed(self) -> Dict[str, float]:
        """
        Calculate total owed by each member (excluding payer).

        Returns:
            Dictionary of {member: amount_owed}
        """
        owed = {}
        for share in self.shares:
            if share.member != self.paid_by:
                owed[share.member] = owed.get(share.member, 0.0) + share.amount
        return owed

    def get_members_owing(self) -> List[str]:
        """
        Get list of members who owe money on this expense.

        Returns:
            List of usernames
        """
        return [share.member for share in self.shares if share.member != self.paid_by]

    def mark_as_paid(self) -> None:
        """Mark expense as paid/settled."""
        self.is_paid = True
        self.updated_at = datetime.utcnow()

    def soft_delete(self) -> None:
        """Soft delete the expense."""
        self.is_deleted = True
        self.updated_at = datetime.utcnow()

    def restore(self) -> None:
        """Restore a soft-deleted expense."""
        self.is_deleted = False
        self.updated_at = datetime.utcnow()

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for MongoDB storage."""
        return {
            'title': self.title,
            'amount': self.amount,
            'groupName': self.group_name,
            'paidBy': self.paid_by,
            'date': self.date,
            'share': [share.to_dict() for share in self.shares],
            'description': self.description,
            'isDeleted': self.is_deleted,
            'isPaid': self.is_paid,
            'createdAt': self.created_at,
            'updatedAt': self.updated_at
        }

    def to_api_response(self) -> Dict[str, Any]:
        """Convert to API response format."""
        return {
            'id': str(self._id) if hasattr(self, '_id') else None,
            'title': self.title,
            'amount': self.amount,
            'groupName': self.group_name,
            'paidBy': self.paid_by,
            'date': self.date.isoformat(),
            'description': self.description,
            'isDeleted': self.is_deleted,
            'isPaid': self.is_paid,
            'shares': [share.to_dict() for share in self.shares],
            'createdAt': self.created_at.isoformat(),
            'updatedAt': self.updated_at.isoformat()
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Expense':
        """
        Create Expense instance from MongoDB document.

        Args:
            data: MongoDB document dictionary

        Returns:
            Expense instance
        """
        # Convert share dictionaries to ExpenseShare objects
        share_dicts = data.get('share', [])
        shares = [ExpenseShare.from_dict(share) for share in share_dicts]

        expense = cls(
            title=data.get('title'),
            amount=data.get('amount', 0.0),
            group_name=data.get('groupName'),
            paid_by=data.get('paidBy'),
            date=data.get('date'),
            shares=shares,
            description=data.get('description'),
            is_deleted=data.get('isDeleted', False),
            is_paid=data.get('isPaid', False)
        )

        # Store MongoDB ObjectId
        if '_id' in data:
            expense._id = data['_id']

        # Store timestamps
        expense.created_at = data.get('createdAt', datetime.utcnow())
        expense.updated_at = data.get('updatedAt', datetime.utcnow())

        return expense
