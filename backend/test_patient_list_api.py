import requests
import json

# Test patient list endpoint
base_url = "http://localhost:8000"

# First login to get token
login_data = {
    "email": "admin@test.com",
    "password": "Admin123!"
}

print("Logging in...")
login_response = requests.post(f"{base_url}/api/v1/auth/login", json=login_data)
print(f"Login Status: {login_response.status_code}")

if login_response.status_code == 200:
    token = login_response.json()["access_token"]
    print(f"Token received: {token[:20]}...")
    
    # Test patient list
    headers = {"Authorization": f"Bearer {token}"}
    print("\nFetching patient list...")
    patients_response = requests.get(f"{base_url}/api/v1/patients", headers=headers)
    print(f"Patient List Status: {patients_response.status_code}")
    
    if patients_response.status_code == 200:
        data = patients_response.json()
        print(f"Success! Found {data['total_count']} patients")
        print(f"Returned {len(data['patients'])} patients in this page")
        if data['patients']:
            print(f"\nFirst patient: {data['patients'][0]['full_name']}")
    else:
        print(f"Error: {patients_response.text}")
else:
    print(f"Login failed: {login_response.text}")
