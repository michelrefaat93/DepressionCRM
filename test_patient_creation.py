"""
Test patient creation through the API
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

# Try to create a patient
print("\nCreating patient...")
patient_data = {
    "full_name": "Test Patient",
    "date_of_birth": "1990-01-01",
    "age": 34,
    "marital_status": "single",
    "employment_status": "employee",
    "email": "testpatient@gmail.com",
    "phone": "555-0123",
    "address": "123 Test St",
    "emergency_contact_name": "Emergency Contact",
    "emergency_contact_phone": "555-0124",
    "medical_history": "No known conditions",
    "current_medications": "None",
    "allergies": "None"
}

headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}

response = requests.post(
    f"{API_URL}/api/v1/patients",
    json=patient_data,
    headers=headers
)

print(f"\nStatus: {response.status_code}")
if response.status_code == 201 or response.status_code == 200:
    print(f"✅ Patient created successfully!")
    print(f"Patient: {response.json()}")
else:
    print(f"❌ Failed to create patient")
    print(f"Response: {response.text}")
