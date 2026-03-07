import requests
import time

print("Testing login...")
start = time.time()

try:
    response = requests.post(
        "http://localhost:8000/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "Admin123!"},
        timeout=10
    )
    
    elapsed = time.time() - start
    
    print(f"Status: {response.status_code}")
    print(f"Time: {elapsed*1000:.0f}ms")
    
    if response.status_code == 200:
        print("✓ Login successful!")
        data = response.json()
        print(f"Access token: {data.get('access_token', 'N/A')[:50]}...")
    else:
        print(f"✗ Login failed!")
        print(f"Response: {response.text}")
        
except requests.exceptions.ConnectionError:
    print("✗ Cannot connect to backend. Is it running?")
except Exception as e:
    print(f"✗ Error: {e}")
