"""
Test login for both users
"""
import requests

API_URL = "http://localhost:8000"

users = [
    {"email": "admin@test.com", "password": "Admin123!"},
    {"email": "testuser@example.com", "password": "TestPass123!"}
]

for user in users:
    print(f"\nTesting login with: {user['email']}")
    print(f"Password: {user['password']}")
    
    response = requests.post(
        f"{API_URL}/api/v1/auth/login",
        json=user
    )
    
    print(f"\nStatus: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ LOGIN SUCCESSFUL!")
        print(f"User: {data.get('user', {}).get('email')}")
        print(f"Role: {data.get('user', {}).get('role')}")
    else:
        print(f"❌ FAILED: {response.text}")
