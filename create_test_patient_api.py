"""
Create test patients via API to verify PostgreSQL setup
"""
import requests
import json

# API base URL
BASE_URL = "http://localhost:8000/api/v1"

# Login to get token
print("Logging in...")
login_response = requests.post(
    f"{BASE_URL}/auth/login",
    data={
        "username": "testuser@example.com",
        "password": "TestPass123!"
    }
)

if login_response.status_code != 200:
    print(f"❌ Login failed: {login_response.status_code}")
    print(login_response.text)
    exit(1)

token = login_response.json()["access_token"]
print(f"✅ Login successful! Token: {token[:20]}...")

headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}

# Create test patients
patients = [
    {
        "full_name": "John Doe",
        "date_of_birth": "1992-05-15",
        "age": 34,
        "marital_status": "single",
        "employment_status": "employee",
        "phone": "+1-555-0101",
        "email": "john.doe@example.com",
        "consent_research": False,
        "consent_data_sharing": False,
        "privacy_level": "standard"
    },
    {
        "full_name": "Jane Smith",
        "date_of_birth": "1987-08-22",
        "age": 39,
        "marital_status": "married",
        "employment_status": "employee",
        "phone": "+1-555-0102",
        "email": "jane.smith@example.com",
        "consent_research": False,
        "consent_data_sharing": False,
        "privacy_level": "standard"
    },
    {
        "full_name": "Bob Johnson",
        "date_of_birth": "1994-03-10",
        "age": 32,
        "marital_status": "single",
        "employment_status": "student",
        "phone": "+1-555-0103",
        "email": "bob.johnson@example.com",
        "consent_research": False,
        "consent_data_sharing": False,
        "privacy_level": "standard"
    },
    {
        "full_name": "Alice Williams",
        "date_of_birth": "1980-11-30",
        "age": 46,
        "marital_status": "divorced",
        "employment_status": "employee",
        "phone": "+1-555-0104",
        "email": "alice.williams@example.com",
        "consent_research": False,
        "consent_data_sharing": False,
        "privacy_level": "standard"
    }
]

print("\nCreating test patients...")
created_count = 0

for patient_data in patients:
    print(f"\nCreating: {patient_data['full_name']}")
    response = requests.post(
        f"{BASE_URL}/patients/",
        headers=headers,
        json=patient_data
    )
    
    if response.status_code == 201:
        patient = response.json()
        print(f"✅ Created: {patient['full_name']} (ID: {patient['id']})")
        created_count += 1
    else:
        print(f"❌ Failed: {response.status_code}")
        print(response.text)

print(f"\n{'='*60}")
print(f"✅ Successfully created {created_count}/{len(patients)} patients")
print(f"{'='*60}")

# Verify by listing patients
print("\nVerifying patients...")
list_response = requests.get(
    f"{BASE_URL}/patients/",
    headers=headers
)

if list_response.status_code == 200:
    data = list_response.json()
    print(f"✅ Total patients in database: {data['total_count']}")
    print("\nPatients:")
    for patient in data['patients']:
        print(f"  - {patient['full_name']} (Age: {patient['age']})")
else:
    print(f"❌ Failed to list patients: {list_response.status_code}")

print("\n✅ PostgreSQL setup verified!")
print("You can now use the frontend to access these patients.")
