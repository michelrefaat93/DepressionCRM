"""
Test login functionality with the test user.
"""
import requests
import json

# API endpoint
BASE_URL = "http://localhost:8000"
LOGIN_URL = f"{BASE_URL}/api/v1/auth/login"

# Test user credentials
test_credentials = {
    "email": "test@example.com",
    "password": "TestPassword123!"
}

print("Testing login with test user...")
print(f"Email: {test_credentials['email']}")
print(f"URL: {LOGIN_URL}")
print()

try:
    # Attempt login
    response = requests.post(LOGIN_URL, json=test_credentials)
    
    print(f"Status Code: {response.status_code}")
    print(f"Response Headers: {dict(response.headers)}")
    print()
    
    if response.status_code == 200:
        print("✓ LOGIN SUCCESSFUL!")
        data = response.json()
        print(f"Access Token: {data.get('access_token', 'N/A')[:50]}...")
        print(f"Token Type: {data.get('token_type', 'N/A')}")
        print(f"Session ID: {data.get('session_id', 'N/A')}")
        print(f"User: {data.get('user', {}).get('email', 'N/A')}")
        print(f"Role: {data.get('user', {}).get('role', 'N/A')}")
    else:
        print("✗ LOGIN FAILED!")
        print(f"Response: {response.text}")
        
except requests.exceptions.ConnectionError as e:
    print(f"✗ CONNECTION ERROR: Cannot connect to {BASE_URL}")
    print(f"Make sure the backend server is running.")
except Exception as e:
    print(f"✗ ERROR: {type(e).__name__}: {e}")
