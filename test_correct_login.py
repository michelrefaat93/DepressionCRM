"""
Test login with correct credentials.
"""
import requests

# Test with testuser@example.com
credentials = {
    "email": "testuser@example.com",
    "password": "TestPass123!"
}

print(f"Testing login with: {credentials['email']}")
response = requests.post("http://localhost:8000/api/v1/auth/login", json=credentials)

print(f"Status: {response.status_code}")
if response.status_code == 200:
    print("✅ LOGIN SUCCESSFUL!")
    data = response.json()
    print(f"User: {data['user']['email']}")
    print(f"Role: {data['user']['role']}")
    print(f"Token: {data['access_token'][:50]}...")
else:
    print(f"❌ FAILED: {response.text}")
