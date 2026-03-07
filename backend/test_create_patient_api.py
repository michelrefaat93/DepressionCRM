import requests
import json
from datetime import datetime

# Test patient creation endpoint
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
    
    # Test patient creation
    headers = {"Authorization": f"Bearer {token}"}
    patient_data = {
        "full_name": "Test Patient",
        "date_of_birth": "1990-01-01",
        "age": 34,
        "marital_status": "single",
        "employment_status": "employee",
        "phone": "555-1234",
        "email": "testpatient@example.com",
        "address": "123 Test St",
        "emergency_contact_name": "Emergency Contact",
        "emergency_contact_phone": "555-5678",
        "medical_history": "None",
        "current_medications": "None",
        "allergies": "None",
        "consent_research": True,
        "consent_data_sharing": True,
        "privacy_level": "standard"
    }
    
    print("\nCreating patient...")
    create_response = requests.post(f"{base_url}/api/v1/patients/", json=patient_data, headers=headers)
    print(f"Create Patient Status: {create_response.status_code}")
    
    if create_response.status_code == 201:
        data = create_response.json()
        print(f"Success! Patient created with ID: {data['id']}")
        print(f"Patient name: {data['full_name']}")
    else:
        print(f"Error: {create_response.text}")
else:
    print(f"Login failed: {login_response.text}")
