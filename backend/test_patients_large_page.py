import requests

# Test patient list with large page size (like the frontend does)
base_url = "http://localhost:8000"

# Login
login_data = {
    "email": "admin@test.com",
    "password": "Admin123!"
}

print("Logging in...")
login_response = requests.post(f"{base_url}/api/v1/auth/login", json=login_data)
print(f"Login Status: {login_response.status_code}")

if login_response.status_code == 200:
    token = login_response.json()["access_token"]
    
    # Test patient list with page_size=1000
    headers = {"Authorization": f"Bearer {token}"}
    print("\nFetching patients with page_size=1000...")
    patients_response = requests.get(f"{base_url}/api/v1/patients?page=1&page_size=1000", headers=headers)
    print(f"Patient List Status: {patients_response.status_code}")
    
    if patients_response.status_code == 200:
        data = patients_response.json()
        print(f"Success! Found {data['total_count']} patients")
        print(f"Returned {len(data['patients'])} patients")
        if data['patients']:
            print(f"\nFirst patient:")
            print(f"  ID: {data['patients'][0]['id']}")
            print(f"  Full Name: {data['patients'][0]['full_name']}")
            print(f"  Age: {data['patients'][0]['age']}")
    else:
        print(f"Error: {patients_response.text}")
else:
    print(f"Login failed: {login_response.text}")
