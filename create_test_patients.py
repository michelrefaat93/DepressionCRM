"""
Create multiple test patients for testing.
"""

import requests
import json

API_URL = "http://localhost:8000/api/v1"

def create_test_patients():
    """Create test patients."""
    
    # Login
    print("Logging in...")
    login_data = {
        "email": "testuser@example.com",
        "password": "TestPass123!"
    }
    
    response = requests.post(f"{API_URL}/auth/login", json=login_data)
    if response.status_code != 200:
        print(f"❌ Login failed: {response.status_code}")
        return
    
    token = response.json()["access_token"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    # Test patients
    test_patients = [
        {
            "full_name": "Jane Smith",
            "date_of_birth": "1985-05-20",
            "age": 39,
            "marital_status": "married",
            "employment_status": "employee"
        },
        {
            "full_name": "Bob Johnson",
            "date_of_birth": "1992-11-10",
            "age": 32,
            "marital_status": "single",
            "employment_status": "student"
        },
        {
            "full_name": "Alice Williams",
            "date_of_birth": "1978-03-15",
            "age": 46,
            "marital_status": "divorced",
            "employment_status": "employee"
        }
    ]
    
    print(f"\nCreating {len(test_patients)} test patients...")
    created_count = 0
    
    for patient_data in test_patients:
        patient_data["consent_analysis"] = True
        patient_data["consent_storage"] = True
        
        response = requests.post(f"{API_URL}/patients", json=patient_data, headers=headers)
        
        if response.status_code == 201:
            patient = response.json()
            print(f"✅ Created: {patient['full_name']} (Age: {patient['age']})")
            created_count += 1
        else:
            print(f"❌ Failed to create {patient_data['full_name']}: {response.status_code}")
    
    print(f"\n🎉 Successfully created {created_count}/{len(test_patients)} patients!")

if __name__ == "__main__":
    print("=" * 80)
    print("Creating Test Patients")
    print("=" * 80)
    create_test_patients()
