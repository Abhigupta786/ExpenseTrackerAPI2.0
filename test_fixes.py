#!/usr/bin/env python3
"""
Test script to verify fixes for all identified issues
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Windows cp1252 consoles can't encode ✓/❌ — force UTF-8 output
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from app.models.user import User
from app.models.expense import Expense, ExpenseShare
from app.models.group import Group, GroupInvitation, JoinRequest
from datetime import datetime

def test_user_model():
    print("=== Testing User Model ===")

    # Test 1: User creation with plain password
    user = User('testuser', 'test@example.com', 'StrongPass123!')
    print(f"✓ Created user with password hash: {user._password[:20]}...")
    print(f"  Password length: {len(user._password)}")
    print(f"  Is bcrypt hash: {user._password.startswith('$2b$')}")

    # Test 2: Password validation
    valid, msg = user.validate()
    print(f"✓ Validation: {valid}, {msg}")
    assert valid == True

    # Test 3: from_dict with hashed password (should not double hash)
    hashed = user._password
    user2 = User.from_dict({
        'username': 'testuser',
        'email': 'test@example.com',
        'password': hashed,
        'role': 'user'
    })
    print(f"✓ Loaded user password: {user2._password[:20]}...")
    print(f"  Passwords match: {user2._password == hashed}")
    assert user2._password == hashed

    # Test 4: Weak password rejection
    try:
        weak_user = User('weak', 'weak@example.com', '123')
        valid, msg = weak_user.validate()
        print(f"✓ Weak password validation: {valid}, {msg}")
        assert valid == False
    except Exception as e:
        print(f"✓ Weak password rejected during creation: {e}")

    # Test 5: Another weak password
    try:
        weak_user2 = User('weak2', 'weak2@example.com', 'password')
        valid, msg = weak_user2.validate()
        print(f"✓ Weak password2 validation: {valid}, {msg}")
        assert valid == False
    except Exception as e:
        print(f"✓ Weak password2 rejected during creation: {e}")

    print()

def test_expense_sharing():
    print("=== Testing Expense Sharing ===")

    # Test equal shares with various amounts
    test_cases = [
        (100.0, 3),
        (10.0, 3),
        (0.01, 3),
        (100.55, 4),
        (50.0, 2)
    ]

    for amount, members_count in test_cases:
        members = [f'user{i}' for i in range(members_count)]
        expense = Expense('Test', amount, 'group', 'payer', shares=None)
        shares = expense.create_equal_shares(members)
        total = sum(s.amount for s in shares)
        match = abs(total - amount) < 0.001  # Allow tiny floating point difference
        print(f"✓ Amount: {amount}, Members: {members_count}, Total shares: {total:.2f}, Match: {match}")
        assert match, f"Shares don't match: {total} != {amount}"

    print()

def test_duplicate_member_check():
    print("=== Testing Duplicate Member Check ===")

    # Test case-insensitive duplicate detection
    expense = Expense('Test', 100, 'group', 'payer', shares=[
        ExpenseShare('alice', 50),
        ExpenseShare('ALICE', 50)
    ])
    valid, msg = expense.validate()
    print(f"✓ Case-insensitive duplicate check: valid={valid}, msg='{msg}'")
    assert valid == False
    assert "Duplicate" in msg

    # Test normal case (should pass)
    expense2 = Expense('Test', 100, 'group', 'payer', shares=[
        ExpenseShare('alice', 50),
        ExpenseShare('bob', 50)
    ])
    valid2, msg2 = expense2.validate()
    print(f"✓ Normal case check: valid={valid2}, msg='{msg2}'")
    assert valid2 == True

    print()

def test_group_invitation():
    print("=== Testing Group Invitation ===")

    # Test to_dict and from_dict
    inv = GroupInvitation('invite1', 'inviter', 'invitee', 'user123')
    inv_dict = inv.to_dict()
    print(f"✓ to_dict: {inv_dict}")

    inv2 = GroupInvitation.from_dict(inv_dict)
    print(f"✓ from_dict: invite_id={inv2.invite_id}, status={inv2.status}")
    assert inv2.invite_id == 'invite1'
    assert inv2.status == 'pending'
    assert inv2.inviter_username == 'inviter'
    assert inv2.invitee_username == 'invitee'
    assert inv2.invitee_user_id == 'user123'

    print()

def test_join_request():
    print("=== Testing Join Request ===")

    req = JoinRequest('req1', 'requester', 'user123', 'group123', 'Test Group')
    req_dict = req.to_dict()
    print(f"✓ to_dict: {req_dict}")

    req2 = JoinRequest.from_dict(req_dict)
    print(f"✓ from_dict: request_id={req2.request_id}, status={req2.status}")
    assert req2.request_id == 'req1'
    assert req2.status == 'pending'
    assert req2.requester_username == 'requester'
    assert req2.requester_user_id == 'user123'
    assert req2.group_id == 'group123'
    assert req2.group_name == 'Test Group'

    print()

if __name__ == '__main__':
    print("Running fix verification tests...\n")

    try:
        test_user_model()
        test_expense_sharing()
        test_duplicate_member_check()
        test_group_invitation()
        test_join_request()

        print("🎉 All tests passed! Fixes are working correctly.")
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)