"""
Test patient list retrieval with decryption.
"""

import requests
import json

API_URL = "http://localhost:8000/api/v1"

def test_patient_list():
    """Test retrieving patient list."""
    
    # Step 1: Login
    print("Step 1: Logging in...")
    login_data = {
        "email": "testuser@example.com",
        "password": "TestPass123!"
    }
    
    response = requests.post(f"{API_URL}/auth/login", json=login_data)
    if response.status_code != 200:
        print(f"❌ Login failed: {response.status_code}")
        print(response.text)
        return
    
    login_result = response.json()
    token = login_result["access_token"]
    print(f"✅ Login successful!")
    
    # Step 2: Get patient list
    print("\nStep 2: Fetching patient list...")
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    response = requests.get(f"{API_URL}/patients", headers=headers)
    
    if response.status_code == 200:
        result = response.json()
        patients = result.get("patients", [])
        total_count = result.get("total_count", 0)
        
        print(f"✅ Retrieved {total_count} patients")
        print("\nPatient List:")
        print("=" * 80)
        
        for i, patient in enumerate(patients, 1):
            print(f"\n{i}. Patient ID: {patient['id']}")
            print(f"   Name: {patient['full_name']}")
            print(f"   Age: {patient['age']}")
            print(f"   DOB: {patient['date_of_birth']}")
            print(f"   Marital Status: {patient['marital_status']}")
            print(f"   Employment: {patient['employment_status']}")
            print(f"   Analysis Count: {patient['analysis_count']}")
            
            # Check if name is still encrypted
            if patient['full_name'].startswith('Z0FBQUFBQn'):
                print(f"   ⚠️  WARNING: Name appears to be encrypted!")
            else:
                print(f"   ✅ Name is decrypted properly")
        
        if total_count == 0:
            print("\n⚠️  No patients found. Create a patient first!")
        
    else:
        print(f"❌ Failed to retrieve patients: {response.status_code}")
        print(response.text)

if __name__ == "__main__":
    print("=" * 80)
    print("Testing Patient List Retrieval with Decryption")
    print("=" * 80)
    test_patient_list()
