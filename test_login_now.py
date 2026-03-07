"""Test login to verify backend is working"""
import requests

print("Testing login...")
try:
    response = requests.post(
        "http://localhost:8000/api/v1/auth/login",
        data={
            "username": "testuser@example.com",
            "password": "TestPass123!"
        },
        timeout=5
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.text}")
    
    if response.status_code == 200:
        print("\n✅ Login successful!")
        data = response.json()
        print(f"Access Token: {data.get('access_token', 'N/A')[:50]}...")
    else:
        print(f"\n❌ Login failed!")
        
except requests.exceptions.ConnectionError:
    print("❌ Cannot connect to backend. Is it running on http://localhost:8000?")
except Exception as e:
    print(f"❌ Error: {e}")
