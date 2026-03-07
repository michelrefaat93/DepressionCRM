"""
Test login with the new admin user
"""
import requests

credentials = {
    "email": "admin@test.com",
    "password": "Admin123!"
}

print(f"Testing login with: {credentials['email']}")
print(f"Password: {credentials['password']}")
print()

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
