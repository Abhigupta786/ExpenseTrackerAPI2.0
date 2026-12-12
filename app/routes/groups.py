"""
Group routes for the Expense Tracker API.
Handles group management, invitations, and member operations.
"""

from flask import Blueprint, request, current_app
from app.models.group import Group, GroupInvitation, JoinRequest
from app.models.user import User
from app.utils.auth import token_required
from app.utils.response import APIResponse
from bson import ObjectId
import datetime
import uuid

# Create groups blueprint
groups_bp = Blueprint('groups', __name__, url_prefix='/groups')

@groups_bp.route('/', methods=['POST'])
@token_required
def create_group():
    """
    Create a new group.

    POST /api/v1/groups/
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "name": "string"
        }

    Returns:
        {
            "success": true,
            "message": "Group created successfully",
            "data": {
                "group": {...}
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    group_name = request.json.get('name')
    if not group_name:
        return APIResponse.bad_request("Group name is required")

    # Optional list of usernames to invite at creation time
    invited_usernames = request.json.get('members') or []
    if not isinstance(invited_usernames, list):
        return APIResponse.bad_request("members must be a list of usernames")

    try:
        username = request.user['username']

        # Check if group name is unique
        existing_group = current_app.groups_collection.find_one({'groupName': group_name})
        if existing_group:
            return APIResponse.conflict("Group name already exists")

        # Create group
        group = Group(name=group_name, owner=username)

        # Add owner as member
        group.members.append(username)

        # Convert to dict and insert (owner only)
        group_dict = group.to_dict()
        result = current_app.groups_collection.insert_one(group_dict)

        # Store ObjectId on group object
        group._id = result.inserted_id

        # Invite the selected members (they become members only after accepting)
        skipped = []
        for invitee in invited_usernames:
            invitee = (invitee or '').strip()
            if not invitee or invitee == username:
                continue
            if invitee in group.members:
                continue

            invitee_user = current_app.users_collection.find_one({'username': invitee})
            if not invitee_user:
                skipped.append(invitee)
                continue

            invitation = GroupInvitation(
                invite_id=str(uuid.uuid4()),
                inviter_username=username,
                invitee_username=invitee,
                invitee_user_id=str(invitee_user['_id'])
            )
            current_app.groups_collection.update_one(
                {'_id': result.inserted_id},
                {'$push': {'invitations': invitation.to_dict()}}
            )

        # Reload so the response reflects pushed invitations
        final_group_data = current_app.groups_collection.find_one({'_id': result.inserted_id})
        response_group = Group.from_dict(final_group_data).to_api_response()

        return APIResponse.success(
            {'group': response_group, 'skippedUsers': skipped},
            "Group created successfully",
            201
        )

    except Exception as e:
        current_app.logger.error(f"Create group error: {e}")
        return APIResponse.server_error(f"Failed to create group: {str(e)}")

@groups_bp.route('/search', methods=['GET'])
@token_required
def search_groups():
    try:
        q = request.args.get('q', '').lower()
        username = request.user['username']
        cursor = current_app.groups_collection.find({
            'groupName': {'$regex': q, '$options': 'i'},
            'members': username
        })
        groups = []
        for g in cursor:
            groups.append({
                'name': g.get('groupName'),
                'members': g.get('members', [])
            })
        return APIResponse.success({'groups': groups}, 'Group search results')
    except Exception as e:
        current_app.logger.error(f"Search groups error: {e}")
        return APIResponse.server_error('Failed to search groups')

@groups_bp.route('/', methods=['GET'])
@token_required
def get_groups():
    """
    Get all groups for current user.

    GET /api/v1/groups/
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Groups retrieved",
            "data": {
                "groups": [...]
            }
        }
    """
    try:
        username = request.user['username']

        # Get groups where user is a member
        cursor = current_app.groups_collection.find({'members': username})

        groups = []
        for group_data in cursor:
            group = Group.from_dict(group_data)
            groups.append(group.to_api_response())

        return APIResponse.success({'groups': groups}, "Groups retrieved")

    except Exception as e:
        current_app.logger.error(f"Get groups error: {e}")
        return APIResponse.server_error(f"Failed to retrieve groups: {str(e)}")

@groups_bp.route('/available', methods=['GET'])
@token_required
def get_available_groups():
    """
    Get all groups the current user is not a member of.

    GET /api/v1/groups/available

    Headers:
        Authorization: Bearer <access_token>
    """
    try:
        username = request.user['username']

        # Find groups where the current user is not a member
        groups_cursor = current_app.groups_collection.find({
            'members': {'$nin': [username]}
        })

        groups = []
        for group_data in groups_cursor:
            group = Group.from_dict(group_data)
            groups.append(group.to_api_response())

        return APIResponse.success(
            {'groups': groups},
            "Available groups retrieved"
        )

    except Exception as e:
        current_app.logger.error(f"Get available groups error: {e}")
        return APIResponse.server_error(
            f"Failed to retrieve available groups: {str(e)}"
        )

@groups_bp.route('/<group_id>', methods=['GET'])
@token_required
def get_group(group_id):
    """
    Get group details.

    GET /api/v1/groups/<group_id>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Group retrieved",
            "data": {
                "group": {...}
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if user is a member
        username = request.user['username']
        if username not in group_data.get('members', []):
            return APIResponse.forbidden("You are not a member of this group")

        group = Group.from_dict(group_data)

        return APIResponse.success({'group': group.to_api_response()}, "Group retrieved")

    except Exception as e:
        current_app.logger.error(f"Get group error: {e}")
        return APIResponse.server_error(f"Failed to retrieve group: {str(e)}")

@groups_bp.route('/<group_id>', methods=['PUT'])
@token_required
def update_group(group_id):
    """
    Update group details.

    PUT /api/v1/groups/<group_id>
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "name": "string" (optional),
            "members": ["username1", "username2"] (optional) - requests to add as members
        }

    Returns:
        {
            "success": true,
            "message": "Group updated successfully",
            "data": {
                "group": {...},
                "invitations_sent": [...]
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        current_user = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if user is the owner
        if group_data.get('owner') != current_user:
            return APIResponse.forbidden("Only group owner can update group")

        # Process member additions - send invitations instead of direct addition
        new_members_request = request.json.get('members')
        invitations_to_send = []

        if new_members_request:
            # Validate members is a list
            if not isinstance(new_members_request, list):
                return APIResponse.bad_request("members must be a list of usernames")

            for username_to_invite in new_members_request:
                username = (username_to_invite or '').strip()
                if not username or username == current_user:
                    continue

                # Skip if user is already a member
                if username in group_data.get('members', []):
                    continue

                # Check if user exists
                invitee_user = current_app.users_collection.find_one({'username': username})
                if not invitee_user:
                    continue

                # Create invitation
                invitation = GroupInvitation(
                    invite_id=str(uuid.uuid4()),
                    inviter_username=current_user,
                    invitee_username=username,
                    invitee_user_id=str(invitee_user['_id'])
                )

                # Add invitation to group
                group = Group.from_dict(group_data)
                success, _ = group.add_invitation(invitation)
                if success:
                    invitations_to_send.append(invitation.to_dict())

            if invitations_to_send:
                # Update group with new invitations
                current_app.groups_collection.update_one(
                    {'_id': ObjectId(group_id)},
                    {'$set': group.to_dict()}
                )
                group_data = group.to_dict()

        # Check if group name is being updated
        new_name = request.json.get('name')
        if new_name and new_name != group_data.get('groupName'):
            # Check if new name already exists
            existing_group = current_app.groups_collection.find_one({
                'groupName': new_name,
                '_id': {'$ne': ObjectId(group_id)}
            })
            if existing_group:
                return APIResponse.conflict("Group name already exists")

        # Update group with name if changed
        update_data = {}
        if new_name:
            update_data['groupName'] = new_name
        update_data['updatedAt'] = datetime.datetime.utcnow()

        if update_data:
            result = current_app.groups_collection.update_one(
                {'_id': ObjectId(group_id)},
                {'$set': update_data}
            )

            if result.modified_count == 0:
                return APIResponse.server_error("Failed to update group")

        # Get updated group
        updated_group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        group = Group.from_dict(updated_group_data)

        return APIResponse.success({
            'group': group.to_api_response(),
            'invitations_sent': invitations_to_send
        }, "Group updated successfully")

    except Exception as e:
        current_app.logger.error(f"Update group error: {e}")
        return APIResponse.server_error(f"Failed to update group: {str(e)}")

@groups_bp.route('/<group_id>', methods=['DELETE'])
@token_required
def delete_group(group_id):
    """
    Delete a group (only owner can delete).

    DELETE /api/v1/groups/<group_id>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Group deleted successfully"
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        username = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if user is the owner
        if group_data.get('owner') != username:
            return APIResponse.forbidden("Only group owner can delete group")

        # Delete group
        result = current_app.groups_collection.delete_one({'_id': ObjectId(group_id)})

        if result.deleted_count == 0:
            return APIResponse.server_error("Failed to delete group")

        return APIResponse.success(message="Group deleted successfully")

    except Exception as e:
        current_app.logger.error(f"Delete group error: {e}")
        return APIResponse.server_error(f"Failed to delete group: {str(e)}")

@groups_bp.route('/<group_id>/invitations', methods=['POST'])
@token_required
def invite_member(group_id):
    """
    Invite a member to join a group.

    POST /api/v1/groups/<group_id>/invitations
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "invitee_username": "string"
        }

    Returns:
        {
            "success": true,
            "message": "Invitation sent",
            "data": {
                "invitation": {...}
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    invitee_username = request.json.get('invitee_username')
    if not invitee_username:
        return APIResponse.bad_request("Invitee username is required")

    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        inviter_username = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if inviter is a member
        if inviter_username not in group_data.get('members', []):
            return APIResponse.forbidden("Only group members can invite")

        # Check if invitee is already a member
        if invitee_username in group_data.get('members', []):
            return APIResponse.bad_request("User is already a member of this group")

        # Get user ID of invitee
        invitee_user = current_app.users_collection.find_one({'username': invitee_username})
        if not invitee_user:
            return APIResponse.not_found("Invited user not found")

        # Create invitation
        invitation = GroupInvitation(
            invite_id=str(uuid.uuid4()),
            inviter_username=inviter_username,
            invitee_username=invitee_username,
            invitee_user_id=str(invitee_user['_id'])
        )

        # Add invitation to group
        group = Group.from_dict(group_data)
        success, message = group.add_invitation(invitation)
        if not success:
            return APIResponse.bad_request(message)

        # Update group with full document
        current_app.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$set': group.to_dict()}
        )

        return APIResponse.success({'invitation': invitation.to_dict()}, message, 201)

    except Exception as e:
        current_app.logger.error(f"Invite member error: {e}")
        return APIResponse.server_error(f"Failed to invite member: {str(e)}")

@groups_bp.route('/invitations/<invite_id>/accept', methods=['POST'])
@token_required
def accept_invitation(invite_id):
    """
    Accept a group invitation.

    POST /api/v1/groups/invitations/<invite_id>/accept
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Invitation accepted",
            "data": {
                "group": {...}
            }
        }
    """
    try:
        # Find invitation
        invitation = None
        group_data = None

        # Search for invitation in all groups
        cursor = current_app.groups_collection.find({})
        for group in cursor:
            for inv in group.get('invitations', []):
                if inv['invite_id'] == invite_id:
                    invitation = inv
                    group_data = group
                    break

            if invitation:
                break

        if not invitation:
            return APIResponse.not_found("Invitation not found")

        # Check if invitation is still pending
        if invitation.get('status') != 'pending':
            return APIResponse.bad_request("Invitation has already been responded to")

        # Check if current user is the invitee
        username = request.user['username']
        if username != invitation.get('invitee_username'):
            return APIResponse.forbidden("You can only accept your own invitations")

        # Accept invitation
        for inv in group_data.get('invitations', []):
            if inv['invite_id'] == invite_id:
                inv['status'] = 'accepted'
                inv['responded_at'] = datetime.datetime.utcnow()
                break

        # Update invitation
        current_app.groups_collection.update_one(
            {'_id': group_data['_id']},
            {'$set': {'invitations': group_data['invitations']}}
        )

        # Add user to group members
        if username not in group_data.get('members', []):
            current_app.groups_collection.update_one(
                {'_id': group_data['_id']},
                {'$push': {'members': username}}
            )

        # Get updated group
        updated_group_data = current_app.groups_collection.find_one({'_id': group_data['_id']})

        return APIResponse.success({'group': Group.from_dict(updated_group_data).to_api_response()}, "Invitation accepted")

    except Exception as e:
        current_app.logger.error(f"Accept invitation error: {e}")
        return APIResponse.server_error(f"Failed to accept invitation: {str(e)}")

@groups_bp.route('/invitations/<invite_id>/reject', methods=['POST'])
@token_required
def reject_invitation(invite_id):
    """
    Reject a group invitation.

    POST /api/v1/groups/invitations/<invite_id>/reject
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Invitation rejected"
        }
    """
    try:
        # Find invitation
        invitation = None
        group_data = None

        # Search for invitation in all groups
        cursor = current_app.groups_collection.find({})
        for group in cursor:
            for inv in group.get('invitations', []):
                if inv['invite_id'] == invite_id:
                    invitation = inv
                    group_data = group
                    break

            if invitation:
                break

        if not invitation:
            return APIResponse.not_found("Invitation not found")

        # Check if invitation is still pending
        if invitation.get('status') != 'pending':
            return APIResponse.bad_request("Invitation has already been responded to")

        # Check if current user is the invitee
        username = request.user['username']
        if username != invitation.get('invitee_username'):
            return APIResponse.forbidden("You can only reject your own invitations")

        # Reject invitation
        for inv in group_data.get('invitations', []):
            if inv['invite_id'] == invite_id:
                inv['status'] = 'rejected'
                inv['responded_at'] = datetime.datetime.utcnow()
                break

        # Update group
        current_app.groups_collection.update_one(
            {'_id': group_data['_id']},
            {'$set': {'invitations': group_data['invitations']}}
        )

        return APIResponse.success(message="Invitation rejected")

    except Exception as e:
        current_app.logger.error(f"Reject invitation error: {e}")
        return APIResponse.server_error(f"Failed to reject invitation: {str(e)}")

@groups_bp.route('/<group_id>/members', methods=['POST'])
@token_required
def add_member(group_id):
    """
    Add a member to a group.

    POST /api/v1/groups/<group_id>/members
    Headers:
        Authorization: Bearer <access_token>
    Request body:
        {
            "username": "string"
        }

    Returns:
        {
            "success": true,
            "message": "Member added",
            "data": {
                "group": {...}
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    username_to_add = request.json.get('username')
    if not username_to_add:
        return APIResponse.bad_request("Username is required")

    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        current_user = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if current user is a member
        if current_user not in group_data.get('members', []):
            return APIResponse.forbidden("Only group members can add new members")

        # Check if user to add is already a member
        if username_to_add in group_data.get('members', []):
            return APIResponse.bad_request("User is already a member of this group")

        # Check if user exists
        user_data = current_app.users_collection.find_one({'username': username_to_add})
        if not user_data:
            return APIResponse.not_found("User to add not found")

        # Add member
        result = current_app.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$push': {'members': username_to_add}}
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to add member")

        # Get updated group
        updated_group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})

        return APIResponse.success({'group': Group.from_dict(updated_group_data).to_api_response()}, "Member added")

    except Exception as e:
        current_app.logger.error(f"Add member error: {e}")
        return APIResponse.server_error(f"Failed to add member: {str(e)}")

@groups_bp.route('/<group_id>/members/<username>', methods=['DELETE'])
@token_required
def remove_member(group_id, username):
    """
    Remove a member from a group.

    DELETE /api/v1/groups/<group_id>/members/<username>
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Member removed",
            "data": {
                "group": {...}
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        current_user = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if current user is a member
        if current_user not in group_data.get('members', []):
            return APIResponse.forbidden("Only group members can remove other members")

        # Check if user to remove is the group owner
        if group_data.get('owner') == username:
            return APIResponse.bad_request("Cannot remove group owner from group")

        # Check if user to remove is in the group
        if username not in group_data.get('members', []):
            return APIResponse.bad_request("User is not a member of this group")

        # Remove member
        result = current_app.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$pull': {'members': username}}
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to remove member")

        # Get updated group
        updated_group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})

        return APIResponse.success({'group': Group.from_dict(updated_group_data).to_api_response()}, "Member removed")

    except Exception as e:
        current_app.logger.error(f"Remove member error: {e}")
        return APIResponse.server_error(f"Failed to remove member: {str(e)}")

@groups_bp.route('/<group_id>/invitations/pending', methods=['GET'])
@token_required
def get_pending_invitations(group_id):
    """
    Get pending invitations for a group.

    GET /api/v1/groups/<group_id>/invitations/pending
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Pending invitations retrieved",
            "data": {
                "invitations": [...]
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        username = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if user is a member
        if username not in group_data.get('members', []):
            return APIResponse.forbidden("You are not a member of this group")

        # Get pending invitations
        pending_invitations = group_data.get('invitations', [])
        pending_invitations = [inv for inv in pending_invitations if inv.get('status') == 'pending']

        return APIResponse.success({'invitations': pending_invitations}, "Pending invitations retrieved")

    except Exception as e:
        current_app.logger.error(f"Get pending invitations error: {e}")
        return APIResponse.server_error(f"Failed to retrieve pending invitations: {str(e)}")

@groups_bp.route('/invitations/my-invitations', methods=['GET'])
@token_required
def get_my_invitations():
    """
    Get all pending invitations for the current user across all groups.

    GET /api/v1/groups/invitations/my-invitations
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "My invitations retrieved",
            "data": {
                "invitations": [...]
            }
        }
    """
    try:
        username = request.user['username']

        # Find all groups where this user has a pending invitation
        cursor = current_app.groups_collection.find(
            {
                'invitations': {
                    '$elemMatch': {
                        'invitee_username': username,
                        'status': 'pending'
                    }
                }
            }
        )

        invitations = []
        for group_data in cursor:
            group_id = str(group_data['_id'])
            group_name = group_data.get('groupName')
            group_owner = group_data.get('owner')
            for inv in group_data.get('invitations', []):
                if inv.get('invitee_username') == username and inv.get('status') == 'pending':
                    invitations.append({
                        'invite_id': inv.get('invite_id'),
                        'group_id': group_id,
                        'group_name': group_name,
                        'group_owner': group_owner,
                        'inviter_username': inv.get('inviter_username'),
                        'created_at': inv.get('created_at')
                    })

        return APIResponse.success({'invitations': invitations}, "My invitations retrieved")

    except Exception as e:
        current_app.logger.error(f"Get my invitations error: {e}")
        return APIResponse.server_error(f"Failed to retrieve invitations: {str(e)}")


@groups_bp.route('/<group_id>/invitations/<invite_id>/resend', methods=['POST'])
@token_required
def resend_invitation(group_id, invite_id):
    """
    Resend a group invitation (if still pending).

    POST /api/v1/groups/<group_id>/invitations/<invite_id>/resend
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Invitation resent",
            "data": {
                "invitation": {...}
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        username = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if user is a member
        if username not in group_data.get('members', []):
            return APIResponse.forbidden("You are not a member of this group")

        # Find invitation
        invitation = None
        for inv in group_data.get('invitations', []):
            if inv['invite_id'] == invite_id:
                invitation = inv
                break

        if not invitation:
            return APIResponse.not_found("Invitation not found")

        # Check if invitation is still pending
        if invitation.get('status') != 'pending':
            return APIResponse.bad_request("Cannot resend accepted or rejected invitation")

        # Resend invitation
        for inv in group_data.get('invitations', []):
            if inv['invite_id'] == invite_id:
                inv['created_at'] = datetime.datetime.utcnow()
                inv['responded_at'] = None
                inv['status'] = 'pending'
                break

        # Update group
        current_app.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$set': {'invitations': group_data['invitations']}}
        )

        return APIResponse.success({'invitation': invitation}, "Invitation resent")

    except Exception as e:
        current_app.logger.error(f"Resend invitation error: {e}")
        return APIResponse.server_error(f"Failed to resend invitation: {str(e)}")


@groups_bp.route('/<group_id>/join-requests', methods=['POST'])
@token_required
def send_join_request(group_id):
    """
    Send a join request to a group (any authenticated user can request to join)

    POST /api/v1/groups/<group_id>/join-requests
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Join request sent",
            "data": {
                "joinRequest": {...}
            }
        }
    """
    if not request.json:
        return APIResponse.bad_request("Missing JSON body")

    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        requester_username = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if user is already a member
        if requester_username in group_data.get('members', []):
            return APIResponse.bad_request("You are already a member of this group")

        # Check if user already has a pending join request for this group
        existing_requests = current_app.groups_collection.find_one(
            {'_id': ObjectId(group_id), 'joinRequests': {
                '$elemMatch': {
                    'requester_username': requester_username,
                    'status': 'pending'
                }
            }}
        )
        if existing_requests:
            return APIResponse.bad_request("You already have a pending join request for this group")

        # Create join request
        join_request = JoinRequest(
            request_id=str(uuid.uuid4()),
            requester_username=requester_username,
            requester_user_id=str(request.user.get('user_id', '')),  # JWT payload contains 'user_id'
            group_id=group_id,
            group_name=group_data.get('groupName')
        )

        # Add join request to group
        # We need to add a joinRequests field to the group document if it doesn't exist
        result = current_app.groups_collection.update_one(
            {'_id': ObjectId(group_id)},
            {'$push': {'joinRequests': join_request.to_dict()}}
        )

        if result.modified_count == 0:
            return APIResponse.server_error("Failed to send join request")

        return APIResponse.success({'joinRequest': join_request.to_dict()}, "Join request sent", 201)

    except Exception as e:
        current_app.logger.error(f"Send join request error: {e}")
        return APIResponse.server_error(f"Failed to send join request: {str(e)}")


@groups_bp.route('/join-requests/<request_id>/approve', methods=['POST'])
@token_required
def approve_join_request(request_id):
    """
    Approve a join request (group owner only)

    POST /api/v1/groups/join-requests/<request_id>/approve
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Join request approved",
            "data": {
                "group": {...}
            }
        }
    """
    try:
        username = request.user['username']

        # Find the join request in any group
        group_data = None
        join_request_index = -1

        # Search for join request in all groups
        cursor = current_app.groups_collection.find({'joinRequests.request_id': request_id})
        for group in cursor:
            group_data = group
            for i, req in enumerate(group.get('joinRequests', [])):
                if req['request_id'] == request_id:
                    join_request_index = i
                    break
            if join_request_index != -1:
                break

        if not group_data or join_request_index == -1:
            return APIResponse.not_found("Join request not found")

        # Get the join request
        join_request = group_data['joinRequests'][join_request_index]

        # Check if request is still pending
        if join_request.get('status') != 'pending':
            return APIResponse.bad_request("Join request has already been responded to")

        # Check if current user is the group owner
        if group_data.get('owner') != username:
            return APIResponse.forbidden("Only group owner can approve join requests")

        # Approve the join request
        group_data['joinRequests'][join_request_index]['status'] = 'approved'
        group_data['joinRequests'][join_request_index]['responded_at'] = datetime.datetime.utcnow()

        # Update the join request in the group
        current_app.groups_collection.update_one(
            {'_id': group_data['_id']},
            {'$set': {'joinRequests': group_data['joinRequests']}}
        )

        # Add user to group members
        requester_username = join_request.get('requester_username')
        if requester_username not in group_data.get('members', []):
            current_app.groups_collection.update_one(
                {'_id': group_data['_id']},
                {'$push': {'members': requester_username}}
            )

        # Get updated group
        updated_group_data = current_app.groups_collection.find_one({'_id': group_data['_id']})

        return APIResponse.success({'group': Group.from_dict(updated_group_data).to_api_response()}, "Join request approved")

    except Exception as e:
        current_app.logger.error(f"Approve join request error: {e}")
        return APIResponse.server_error(f"Failed to approve join request: {str(e)}")


@groups_bp.route('/join-requests/<request_id>/reject', methods=['POST'])
@token_required
def reject_join_request(request_id):
    """
    Reject a join request (group owner only)

    POST /api/v1/groups/join-requests/<request_id>/reject
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Join request rejected"
        }
    """
    try:
        username = request.user['username']

        # Find the join request in any group
        group_data = None
        join_request_index = -1

        # Search for join request in all groups
        cursor = current_app.groups_collection.find({'joinRequests.request_id': request_id})
        for group in cursor:
            group_data = group
            for i, req in enumerate(group.get('joinRequests', [])):
                if req['request_id'] == request_id:
                    join_request_index = i
                    break
            if join_request_index != -1:
                break

        if not group_data or join_request_index == -1:
            return APIResponse.not_found("Join request not found")

        # Get the join request
        join_request = group_data['joinRequests'][join_request_index]

        # Check if request is still pending
        if join_request.get('status') != 'pending':
            return APIResponse.bad_request("Join request has already been responded to")

        # Check if current user is the group owner
        if group_data.get('owner') != username:
            return APIResponse.forbidden("Only group owner can reject join requests")

        # Reject the join request
        group_data['joinRequests'][join_request_index]['status'] = 'rejected'
        group_data['joinRequests'][join_request_index]['responded_at'] = datetime.datetime.utcnow()

        # Update the join request in the group
        current_app.groups_collection.update_one(
            {'_id': group_data['_id']},
            {'$set': {'joinRequests': group_data['joinRequests']}}
        )

        return APIResponse.success(message="Join request rejected")

    except Exception as e:
        current_app.logger.error(f"Reject join request error: {e}")
        return APIResponse.server_error(f"Failed to reject join request: {str(e)}")


@groups_bp.route('/<group_id>/join-requests/pending', methods=['GET'])
@token_required
def get_pending_join_requests(group_id):
    """
    Get pending join requests for a group (group owner only)

    GET /api/v1/groups/<group_id>/join-requests/pending
    Headers:
        Authorization: Bearer <access_token>

    Returns:
        {
            "success": true,
            "message": "Pending join requests retrieved",
            "data": {
                "joinRequests": [...]
            }
        }
    """
    try:
        # Validate ObjectId
        if not ObjectId.is_valid(group_id):
            return APIResponse.bad_request("Invalid group ID")

        username = request.user['username']

        # Get group
        group_data = current_app.groups_collection.find_one({'_id': ObjectId(group_id)})
        if not group_data:
            return APIResponse.not_found("Group not found")

        # Check if user is the group owner
        if group_data.get('owner') != username:
            return APIResponse.forbidden("Only group owner can view join requests")

        # Get pending join requests
        pending_requests = group_data.get('joinRequests', [])
        pending_requests = [req for req in pending_requests if req.get('status') == 'pending']

        return APIResponse.success({'joinRequests': pending_requests}, "Pending join requests retrieved")

    except Exception as e:
        current_app.logger.error(f"Get pending join requests error: {e}")
        return APIResponse.server_error(f"Failed to retrieve pending join requests: {str(e)}")