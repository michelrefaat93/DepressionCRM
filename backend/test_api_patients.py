#!/usr/bin/env python3

import requests
import json

# Test the patients API directly
BASE_URL = "http://localhost:8000"

print("Testing patients API directly...")

try:
    # First, login to get a token
    print("1. Logging in...")
    login_response = requests.post(f"{BASE_URL}/auth/login", json={
        "email": "test@example.com",
        "password": "TestPassword123!"
    })
    
    if login_response.status_code == 200:
        token = login_response.json()["access_token"]
        print(f"✓ Login successful, got token: {token[:20]}...")
        
        # Test patients endpoint
        print("\n2. Testing patients endpoint...")
        headers = {"Authorization": f"Bearer {token}"}
        patients_response = requests.get(f"{BASE_URL}/patients", headers=headers)
        
        print(f"Status code: {patients_response.status_code}")
        
        if patients_response.status_code == 200:
            patients_data = patients_response.json()
            print(f"✓ Patients API successful")
            print(f"Response: {json.dumps(patients_data, indent=2)}")
            
            if patients_data.get("patients"):
                print(f"\nFound {len(patients_data['patients'])} patients:")
                for patient in patients_data["patients"]:
                    print(f"  - ID: {patient.get('id')}")
                    print(f"    Name: {patient.get('fullName', 'N/A')}")
                    print(f"    Age: {patient.get('age', 'N/A')}")
                    print(f"    Email: {patient.get('email', 'N/A')}")
            else:
                print("No patients found in response")
        else:
            print(f"✗ Patients API failed: {patients_response.text}")
    else:
        print(f"✗ Login failed: {login_response.text}")

except Exception as e:
    print(f"✗ Error: {e}")

print("\nAPI test complete!")