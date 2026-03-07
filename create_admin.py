"""
Quick script to create an admin user for the CRM.
"""

import requests
import json

# API endpoint
url = "http://localhost:8000/api/auth/register"

# Admin user data
admin_data = {
    "email": "admin@example.com",
    "password": "SecurePassword123!",
    "first_name": "Admin",
    "last_name": "User",
    "role": "admin"
}

print("=" * 60)
print("Creating Admin User for Depression Analysis CRM")
print("=" * 60)
print()

try:
    # Send registration request
    response = requests.post(url, json=admin_data)
    
    if response.status_code == 200 or response.status_code == 201:
        print("✅ SUCCESS! Admin user created successfully!")
        print()
        print("Login Credentials:")
        print("-" * 60)
        print(f"Email:    {admin_data['email']}")
        print(f"Password: {admin_data['password']}")
        print("-" * 60)
        print()
        print("You can now login at: http://localhost:3000")
        print()
        
        # Print response
        result = response.json()
        if 'access_token' in result:
            print("Access Token:", result['access_token'][:50] + "...")
        
    elif response.status_code == 400:
        error = response.json()
        if 'already exists' in str(error).lower():
            print("ℹ️  Admin user already exists!")
            print()
            print("Login Credentials:")
            print("-" * 60)
            print(f"Email:    {admin_data['email']}")
            print(f"Password: {admin_data['password']}")
            print("-" * 60)
            print()
            print("You can login at: http://localhost:3000")
        else:
            print(f"❌ Error: {error}")
    else:
        print(f"❌ Failed to create user. Status code: {response.status_code}")
        print(f"Response: {response.text}")
        
except requests.exceptions.ConnectionError:
    print("❌ ERROR: Cannot connect to backend server!")
    print()
    print("Please make sure the backend is running:")
    print("  cd depression-analysis-crm/backend")
    print("  python -m uvicorn app.main:app --reload")
    
except Exception as e:
    print(f"❌ Error: {e}")

print()
print("=" * 60)
