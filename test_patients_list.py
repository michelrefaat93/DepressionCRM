"""
Test loading patients list
"""
import requests

API_URL = "http://localhost:8000"

# First login to get token
print("Logging in...")
login_response = requests.post(
    f"{API_URL}/api/v1/auth/login",
    json={"email": "admin@test.com", "password": "Admin123!"}
)

if login_response.status_code != 200:
    print(f"❌ Login failed: {login_response.text}")
    exit(1)

token = login_response.json()["access_token"]
print(f"✅ Logged in successfully")

# Try to load patients
print("\nLoading patients...")
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}

response = requests.get(
    f"{API_URL}/api/v1/patients",
    headers=headers
)

print(f"\nStatus: {response.status_code}")
if response.status_code == 200:
    data = response.json()
    print(f"✅ Patients loaded successfully!")
    print(f"Total patients: {data.get('total', 0)}")
    print(f"Patients in response: {len(data.get('patients', []))}")
    if data.get('patients'):
        print(f"\nFirst patient:")
        patient = data['patients'][0]
        print(f"  ID: {patient.get('id')}")
        print(f"  Name: {patient.get('fullName', patient.get('full_name'))}")
        print(f"  Age: {patient.get('age')}")
else:
    print(f"❌ Failed to load patients")
    print(f"Response: {response.text}")
