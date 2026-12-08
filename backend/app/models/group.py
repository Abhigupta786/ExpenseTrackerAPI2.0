"""
Group model for expense tracking groups.
"""

from datetime import datetime
from typing import List, Dict, Any, Optional
from bson import ObjectId

from app.utils.validators import validate_group_name


class GroupMember:
    """Representation of a group member."""

    def __init__(self, username: str, user_id: Optional[str] = None):
        """
        Initialize a group member.

        Args:
            username: Member username
            user_id: MongoDB user ID (optional)
        """
        self.username = username
        self.user_id = user_id
        self.joined_at = datetime.utcnow()

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            'username': self.username,
            'user_id': self.user_id,
            'joined_at': self.joined_at
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'GroupMember':
        """Create from dictionary."""
        member = cls(
            username=data.get('username'),
            user_id=data.get('user_id')
        )
        if 'joined_at' in data:
            member.joined_at = data['joined_at']
        return member


class GroupInvitation:
    """Representation of a group invitation."""

    def __init__(
        self,
        invite_id: str,
        inviter_username: str,
        invitee_username: str,
        invitee_user_id: str
    ):
        """
        Initialize a group invitation.

        Args:
            invite_id: Unique invitation ID
            inviter_username: Username of person who sent invitation
            invitee_username: Username of person invited
            invitee_user_id: MongoDB ID of person invited
        """
        self.invite_id = invite_id
        self.inviter_username = inviter_username
        self.invitee_username = invitee_username
        self.invitee_user_id = invitee_user_id
        self.created_at = datetime.utcnow()
        self.status = 'pending'  # pending, accepted, rejected
        self.responded_at = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            'invite_id': self.invite_id,
            'inviter_username': self.inviter_username,
            'invitee_username': self.invitee_username,
            'invitee_user_id': self.invitee_user_id,
            'created_at': self.created_at,
            'status': self.status,
            'responded_at': self.responded_at
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'GroupInvitation':
        """Create from dictionary."""
        invitation = cls(
            invite_id=data.get('invite_id'),
            inviter_username=data.get('inviter_username'),
            invitee_username=data.get('invitee_username'),
            invitee_user_id=data.get('invitee_user_id')
        )
        invitation.created_at = data.get('created_at', datetime.utcnow())
        invitation.status = data.get('status', 'pending')
        invitation.responded_at = data.get('responded_at')
        return invitation


class JoinRequest:
    """Representation of a user's request to join a group."""

    def __init__(
        self,
        request_id: str,
        requester_username: str,
        requester_user_id: str,
        group_id: str,
        group_name: str
    ):
        """
        Initialize a join request.

        Args:
            request_id: Unique request ID
            requester_username: Username of person requesting to join
            requester_user_id: MongoDB ID of person requesting to join
            group_id: MongoDB ID of the group being requested
            group_name: Name of the group being requested
        """
        self.request_id = request_id
        self.requester_username = requester_username
        self.requester_user_id = requester_user_id
        self.group_id = group_id
        self.group_name = group_name
        self.created_at = datetime.utcnow()
        self.status = 'pending'  # pending, approved, rejected
        self.responded_at = None

    def approve(self):
        """Mark join request as approved."""
        self.status = 'approved'
        self.responded_at = datetime.utcnow()

    def reject(self):
        """Mark join request as rejected."""
        self.status = 'rejected'
        self.responded_at = datetime.utcnow()

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            'request_id': self.request_id,
            'requester_username': self.requester_username,
            'requester_user_id': self.requester_user_id,
            'group_id': self.group_id,
            'group_name': self.group_name,
            'created_at': self.created_at,
            'status': self.status,
            'responded_at': self.responded_at
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'JoinRequest':
        """Create from dictionary."""
        request = cls(
            request_id=data.get('request_id'),
            requester_username=data.get('requester_username'),
            requester_user_id=data.get('requester_user_id'),
            group_id=data.get('group_id'),
            group_name=data.get('group_name')
        )
        request.created_at = data.get('created_at', datetime.utcnow())
        request.status = data.get('status', 'pending')
        request.responded_at = data.get('responded_at')
        return request


class Group:
    """Group model for expense tracking."""

    def __init__(
        self,
        name: str,
        owner: str,
        members: Optional[List[str]] = None,
        invitations: Optional[List[GroupInvitation]] = None
    ):
        """
        Initialize a new Group.

        Args:
            name: Group name
            owner: Username of group owner
            members: List of member usernames (optional)
            invitations: List of pending invitations (optional)
        """
        self.name = name
        self.owner = owner
        self.members = members or []
        self.invitations = invitations or []
        self.join_requests = []
        self.created_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def validate(self) -> tuple[bool, str]:
        """
        Validate group data.

        Returns:
            (is_valid, error_message)
        """
        # Validate group name
        is_valid_name, name_msg = validate_group_name(self.name)
        if not is_valid_name:
            return False, f"Invalid group name: {name_msg}"

        # Validate owner is in members list
        if self.owner not in self.members:
            self.members.append(self.owner)

        # Check for duplicate members
        if len(self.members) != len(set(self.members)):
            return False, "Duplicate members found in group"

        return True, "Valid"

    def add_member(self, username: str) -> tuple[bool, str]:
        """
        Add a member to the group.

        Args:
            username: Username to add

        Returns:
            (success, message)
        """
        if username in self.members:
            return False, f"{username} is already a member of this group"

        self.members.append(username)
        self.updated_at = datetime.utcnow()
        return True, f"{username} added to group"

    def remove_member(self, username: str) -> tuple[bool, str]:
        """
        Remove a member from the group.

        Args:
            username: Username to remove

        Returns:
            (success, message)
        """
        if username not in self.members:
            return False, f"{username} is not a member of this group"

        if username == self.owner:
            return False, "Cannot remove group owner from group"

        self.members.remove(username)
        self.updated_at = datetime.utcnow()
        return True, f"{username} removed from group"

    def is_member(self, username: str) -> bool:
        """
        Check if user is a member of the group.

        Args:
            username: Username to check

        Returns:
            True if member, False otherwise
        """
        return username in self.members

    def is_owner(self, username: str) -> bool:
        """
        Check if user is the owner of the group.

        Args:
            username: Username to check

        Returns:
            True if owner, False otherwise
        """
        return username == self.owner

    def add_invitation(self, invitation: GroupInvitation) -> tuple[bool, str]:
        """
        Add an invitation to the group.

        Args:
            invitation: GroupInvitation instance

        Returns:
            (success, message)
        """
        # Check if user is already a member
        if invitation.invitee_username in self.members:
            return False, f"{invitation.invitee_username} is already a member"

        # Check for duplicate pending invitations
        for inv in self.invitations:
            if inv.invitee_username == invitation.invitee_username and inv.status == 'pending':
                return False, f"Invitation already sent to {invitation.invitee_username}"

        self.invitations.append(invitation)
        self.updated_at = datetime.utcnow()
        return True, f"Invitation sent to {invitation.invitee_username}"

    def get_pending_invitations(self) -> List[GroupInvitation]:
        """Get list of pending invitations."""
        return [inv for inv in self.invitations if inv.status == 'pending']

    def get_pending_join_requests(self) -> List[Dict[str, Any]]:
        """Get list of pending join requests."""
        return [req for req in self.join_requests if req.get('status') == 'pending']

    def get_invitation_by_id(self, invite_id: str) -> Optional[GroupInvitation]:
        """Get invitation by ID."""
        for invitation in self.invitations:
            if invitation.invite_id == invite_id:
                return invitation
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for MongoDB storage."""
        return {
            'groupName': self.name,
            'owner': self.owner,
            'members': self.members,
            'invitations': [inv.to_dict() for inv in self.invitations],
            'joinRequests': self.join_requests,
            'createdAt': self.created_at,
            'updatedAt': self.updated_at
        }

    def to_api_response(self) -> Dict[str, Any]:
        """Convert to API response format."""
        return {
            'id': str(self._id) if hasattr(self, '_id') else None,
            'name': self.name,
            'owner': self.owner,
            'members': self.members,
            'memberCount': len(self.members),
            'pendingInvitations': len(self.get_pending_invitations()),
            'pendingJoinRequests': len(self.get_pending_join_requests()),
            'createdAt': self.created_at.isoformat(),
            'updatedAt': self.updated_at.isoformat()
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Group':
        """
        Create Group instance from MongoDB document.

        Args:
            data: MongoDB document dictionary

        Returns:
            Group instance
        """
        group = cls(
            name=data.get('groupName'),
            owner=data.get('owner'),
            members=data.get('members', [])
        )

        # Convert invitation dictionaries to GroupInvitation objects
        invitation_dicts = data.get('invitations', [])
        group.invitations = [
            GroupInvitation.from_dict(inv) for inv in invitation_dicts
        ]

        # Convert join request dictionaries to dict list
        group.join_requests = list(data.get('joinRequests', []))

        # Store MongoDB ObjectId
        if '_id' in data:
            group._id = data['_id']

        # Store timestamps
        group.created_at = data.get('createdAt', datetime.utcnow())
        group.updated_at = data.get('updatedAt', datetime.utcnow())

        return group
