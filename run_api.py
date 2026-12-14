#!/usr/bin/env python3
"""
Expense Tracker API v2.0 - Runner Script
Starts the Flask API server in the background and creates a test user.

Usage:
    python run_api.py
"""

import os
import subprocess
import sys
import time
import json
import urllib.request
import urllib.error

def start_api():
    """Start the Flask API server in the background"""
    api_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(api_dir)

    # Kill any existing process on port 5000
    ps_cmd = "Get-NetTCPConnection -LocalPort 5000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
    subprocess.run(
        ["powershell", "-Command", ps_cmd]
    )

    # Start the Flask app
    python_exe = os.path.join(api_dir, ".venv", "Scripts", "python.exe")
    if not os.path.exists(python_exe):
        python_exe = sys.executable

    proc = subprocess.Popen(
        [python_exe, "app.py"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=api_dir
    )

    print(f"🚀 Starting Expense Tracker API v2.0 (PID: {proc.pid})...")
    time.sleep(4)

    if proc.poll() is not None:
        print("❌ API failed to start")
        stdout, stderr = proc.communicate()
        print(f"STDOUT: {stdout}")
        print(f"STDERR: {stderr}")
        return False

    print("✅ API server started on http://localhost:5000")
    return True

def check_health():
    """Check API health endpoint"""
    try:
        response = urllib.request.urlopen('http://localhost:5000/api/v1/auth/health', timeout=5)
        data = json.loads(response.read().decode())
        print(f"✅ Health check passed: {data['data']['status']}")
        return True
    except Exception as e:
        print(f"❌ Health check failed: {e}")
        return False

def create_test_user():
    """Create test user testuser123"""
    data = json.dumps({
        'username': 'testuser123',
        'email': 'testuser123@example.com',
        'password': 'TestUser123!'
    }).encode()

    req = urllib.request.Request(
        'http://localhost:5000/api/v1/auth/signup',
        data=data,
        headers={'Content-Type': 'application/json'}
    )

    try:
        response = urllib.request.urlopen(req)
        result = json.loads(response.read().decode())
        user = result['data']['user']
        print(f"\n✅ Test user created: {user['username']} (ID: {user['id']})")
        print(f"   Email: {user['email']}")
        print(f"   Role: {user['role']}")
        print(f"   Date Joined: {user['dateJoined']}")
        print(f"\n🔑 Access Token: {result['data']['access_token'][:50]}...")
        print(f"🔑 Refresh Token: {result['data']['refresh_token'][:50]}...")
        return result
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        if 'already exists' in error_body.lower():
            print(f"\nℹ️  User testuser123 already exists")
            return None
        print(f"❌ Error creating user: {error_body}")
        return None

def main():
    print("=" * 60)
    print("Expense Tracker API v2.0 - Runner")
    print("=" * 60)

    if not start_api():
        sys.exit(1)

    if not check_health():
        print("❌ API not responding, exiting")
        sys.exit(1)

    # Create test user
    result = create_test_user()

    print("\n" + "=" * 60)
    print("✅ Expense Tracker API v2.0 is running!")
    print("   URL: http://localhost:5000")
    print("   Health: http://localhost:5000/api/v1/auth/health")
    print("=" * 60)

    # Keep the process running
    print("\nPress Ctrl+C to stop the server...")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Shutting down...")

if __name__ == "__main__":
    main()
