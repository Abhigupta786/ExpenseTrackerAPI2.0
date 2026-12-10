"""
Group service.
Handles business logic for group operations.
"""

from datetime import datetime
from typing import List, Dict, Any, Optional
from bson import ObjectId

from app.models.group import Group, GroupInvitation
from app.models.user import User


class GroupService:
    """Service for group operations."""

    def __init__(self, db):
        """
        Initialize group service.

        Args:
            db: Database instance from Flask app
        """
        self.groups_collection = db['Groups']
        self.users_collection = db['Users']

    def create_group(self, name: str, owner_username: str) -> tuple[bool, str, Dict]:
        """
        Create a new group.

        Args:
            name: Group name
            owner_username: Owner username

        Returns:
            (success, message, group_data)
        """
        # Validate group name
        is_valid_name, name_msg = validate_group_name(name)
        if not is_valid_name:
            return False, f"Invalid group name: {name_msg}", {}

        # Check if group name already exists
        if self.groups_collection.find_one({'groupName': name}):
            return False, "Group name already exists", {}

        # Create group
        group = Group(name=name, owner=owner_username)
        group_dict = group.to_dict()

        # Insert into database
        result = self.groups_collection.insert_one(group_dict)
        group._id = result.inserted_id

        # Add owner as member
        group.members.append(owner_username)

        return True, "Group created successfully", group.to_api_response()

    def get_groups_for_user(self, username: str) -> List[Dict[str, Any]]:
        """
        Get all groups for a user.

        Args:
            username: Username to lookup

        Returns:
            List of group API responses
        """
        groups = []
        cursor = self.groups_collection.find({'members': username})

        for group_data in cursor:
            group = Group.from_dict(group_data)
            groups.append(group.to_api_response())

        return groups

    def get_group_by_id(self, group_id: str, username: str) -> Dict[str, Any]:
        """
        Get group details by ID.

        Args:
            group_id: Group ID
            username: Current user username

        Returns:
            Group API response or error dict
        """
        if not ObjectId.is_valid(group_id):
            return {"error": "Invalid group ID"}

        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return {"error": "Group not found"}

        # Check if user is a member
        if username not in group_data.get('members', []):
            return {"error": "You are not a member of this group"}

        group = Group.from_dict(group_data)
        return group.to_api_response()

    def update_group(self, group_id: str, name: Optional[str] = None) -> tuple[bool, str, Dict]:
        """
        Update group details.

        Args:
            group_id: Group ID
            name: New group name (optional)

        Returns:
            (success, message, group_data or error)
        """
        if not ObjectId.is_valid(group_id):
            return False, "Invalid group ID", {}

        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return False, "Group not found", {}

        # Check if user is owner
        if group_data.get('owner') != username:
            return False, "Only group owner can update", {}

        # Update group name if provided
        update_data = {}
        if name and name != group_data.get('groupName'):
            # Check if new name exists
            if self.groups_collection.find_one({
                'groupName': name,
                '_id': {'$ne': ObjectId(group_id)}
            }):
                return False, "Group name already exists", {}

            update_data['groupName'] = name

        if not update_data:
            return False, "No valid fields to update", {}

        # Add update timestamp
        update_data['updatedAt'] = datetime.datetime.utcnow()

        # Update in database
        result = self.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$set': update_data}
        )

        if result.modified_count == 0:
            return False, "Failed to update group", {}

        # Get updated group
        updated_group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        group = Group.from_dict(updated_group_data)

        return True, "Group updated successfully", group.to_api_response()

    def delete_group(self, group_id: str, username: str) -> tuple[bool, str]:
        """
        Delete a group.

        Args:
            group_id: Group ID
            username: Current user username

        Returns:
            (success, message)
        """
        if not ObjectId.is_valid(group_id):
            return False, "Invalid group ID"

        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return False, "Group not found"

        # Check if user is owner
        if group_data.get('owner') != username:
            return False, "Only group owner can delete group"

        # Delete group
        result = self.groups_collection.delete_one({'_id': ObjectId(group_id)})

        if result.deleted_count == 0:
            return False, "Failed to delete group"

        return True, "Group deleted successfully"

    def add_member(self, group_id: str, username: str, current_user: str) -> tuple[bool, str]:
        """
        Add a member to a group.

        Args:
            group_id: Group ID
            username: Username to add
            current_user: Current user username

        Returns:
            (success, message)
        """
        if not ObjectId.is_valid(group_id):
            return False, "Invalid group ID"

        # Get group
        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return False, "Group not found"

        # Check if current user is a member
        if current_user not in group_data.get('members', []):
            return False, "Only group members can add new members"

        # Check if user is already a member
        if username in group_data.get('members', []):
            return False, f"{username} is already a member"

        # Add member
        self.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$push': {'members': username}}
        )

        return True, f"{username} added to group"

    def get_pending_invitations(self, group_id: str) -> List[Dict[str, Any]]:
        """
        Get pending invitations for a group.

        Args:
            group_id: Group ID

        Returns:
            List of invitation dictionaries
        """
        if not ObjectId.is_valid(group_id):
            return []

        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return []

        return [inv.to_dict() for inv in group_data.get('invitations', []) if inv.get('status') == 'pending']

    def accept_invitation(self, group_id: str, invite_id: str, username: str) -> tuple[bool, str]:
        """
        Accept a group invitation.

        Args:
            group_id: Group ID
            invite_id: Invitation ID
            username: Current user username

        Returns:
            (success, message)
        """
        # Find invitation
        invitation = None
        group_data = None

        # Search for invitation in all groups
        cursor = self.groups_collection.find({})
        for group in cursor:
            for inv in group.get('invitations', []):
                if inv['invite_id'] == invite_id:
                    invitation = inv
                    group_data = group
                    break

            if invitation:
                break

        if not invitation:
            return False, "Invitation not found"

        if invitation.get('status') != 'pending':
            return False, "Invitation already responded to"

        if username != invitation.get('invitee_username'):
            return False, "You can only accept your own invitations"

        # Accept invitation
        for inv in group_data.get('invitations', []):
            if inv['invite_id'] == invite_id:
                inv['status'] = 'accepted'
                inv['responded_at'] = datetime.datetime.utcnow()
                break

        # Add user to group members
        self.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$push': {'members': username}}
        )

        return True, "Invitation accepted"

    def reject_invitation(self, group_id: str, invite_id: str, username: str) -> tuple[bool, str]:
        """
        Reject a group invitation.

        Args:
            group_id: Group ID
            invite_id: Invitation ID
            username: Current user username

        Returns:
            (success, message)
        """
        # Find invitation
        invitation = None
        group_data = None

        # Search for invitation in all groups
        cursor = self.groups_collection.find({})
        for group in cursor:
            for inv in group.get('invitations', []):
                if inv['invite_id'] == invite_id:
                    invitation = inv
                    group_data = group
                    break

            if invitation:
                break

        if not invitation:
            return False, "Invitation not found"

        if invitation.get('status') != 'pending':
            return False, "Invitation already responded to"

        if username != invitation.get('invitee_username'):
            return False, "You can only reject your own invitations"

        # Reject invitation
        for inv in group_data.get('invitations', []):
            if inv['invite_id'] == invite_id:
                inv['status'] = 'rejected'
                inv['responded_at'] = datetime.datetime.utcnow()
                break

        # Update group
        self.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$set': {'invitations': group_data['invitations']}}
        )

        return True, "Invitation rejected"

    def add_member(self, group_id: str, username: str, current_user: str) -> tuple[bool, str]:
        """
        Add a member to a group.

        Args:
            group_id: Group ID
            username: Username to add
            current_user: Current user username

        Returns:
            (success, message)
        """
        if not ObjectId.is_valid(group_id):
            return False, "Invalid group ID"

        # Get group
        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return False, "Group not found"

        # Check if current user is a member
        if current_user not in group_data.get('members', []):
            return False, "Only group members can add new members"

        # Check if user already exists
        if username not in group_data.get('members', []):
            # Get user ID
            user_data = self.users_collection.find_one({'username': username})
            if not user_data:
                return False, "User not found"

            # Add member
            self.groups_collection.update_one(
                {'_id': ObjectId(group_id)},
                {'$push': {'members': username}}
            )

            return True, f"{username} added to group"

        return False, f"{username} is already a member"

    def remove_member(self, group_id: str, username: str, current_user: str) -> tuple[bool, str]:
        """
        Remove a member from a group.

        Args:
            group_id: Group ID
            username: Username to remove
            current_user: Current user username

        Returns:
            (success, message)
        """
        if not ObjectId.is_valid(group_id):
            return False, "Invalid group ID"

        # Get group
        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return False, "Group not found"

        # Check if current user is a member
        if current_user not in group_data.get('members', []):
            return False, "Only group members can remove other members"

        # Check if user to remove is owner
        if group_data.get('owner') == username:
            return False, "Cannot remove group owner from group"

        # Check if user is in group
        if username not in group_data.get('members', []):
            return False, "User is not a member of this group"

        # Remove member
        self.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$pull': {'members': username}}
        )

        return True, f"{username} removed from group"

    def get_member_count(self, group_id: str) -> int:
        """
        Get member count for a group.

        Args:
            group_id: Group ID

        Returns:
            Member count
        """
        if not ObjectId.is_valid(group_id):
            return 0

        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return 0

        return len(group_data.get('members', []))

    def get_pending_invitations(self, group_id: str) -> List[Dict[str, Any]]:
        """
        Get pending invitations for a group.

        Args:
            group_id: Group ID

        Returns:
            List of pending invitation dictionaries
        """
        if not ObjectId.is_valid(group_id):
            return []

        group_data = self.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return []

        return [inv.to_dict() for inv in group_data.get('invitations', []) if inv.get('status') == 'pending']

    def get_invitation_by_id(self, group_id: str, invite_id: str) -> Optional[Dict[str, Any]]:
        """
        Get invitation by ID.

        Args:
            group_id: Group ID
            invite_id: Invitation ID

        Returns:
            Invitation dictionary or None
        """
        if not ObjectId.is_valid(group_id):
            return None

        cursor = self.groups_collection.find({'_id': ObjectId(group_id)})
        for group in cursor:
            for inv in group.get('invitations', []):
                if inv['invite_id'] == invite_id:
                    return inv

        return None