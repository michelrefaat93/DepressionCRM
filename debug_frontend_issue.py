"""
Debug script to check what the frontend is receiving
"""
import requests
import json

print("=" * 80)
print("DEBUGGING FRONTEND PATIENT LOADING ISSUE")
print("=" * 80)

# Step 1: Login
print("\n1. Logging in...")
login_response = requests.post(
    'http://localhost:8000/api/v1/auth/login',
    json={'email': 'testuser@example.com', 'password': 'TestPass123!'}
)
token = login_response.json()['access_token']
print("✓ Login successful")

# Step 2: Get patients (what the API returns)
print("\n2. Fetching patients from API...")
patients_response = requests.get(
    'http://localhost:8000/api/v1/patients/',
    headers={'Authorization': f'Bearer {token}'}
)
data = patients_response.json()

print(f"✓ API returned {len(data['patients'])} patients")
print(f"✓ Response status: {patients_response.status_code}")

# Step 3: Analyze each patient
print("\n3. Analyzing patient data:")
print("-" * 80)

for i, patient in enumerate(data['patients'], 1):
    print(f"\nPatient {i}:")
    print(f"  ID: {patient['id']}")
    print(f"  full_name (snake_case): '{patient['full_name']}'")
    print(f"  age: {patient['age']}")
    print(f"  marital_status: {patient['marital_status']}")
    print(f"  employment_status: {patient['employment_status']}")
    
    # Check if name is empty
    if not patient['full_name'] or patient['full_name'].strip() == '':
        print(f"  ❌ NAME IS EMPTY!")
    else:
        print(f"  ✓ Name is present: '{patient['full_name']}'")

# Step 4: Simulate camelCase conversion (what frontend does)
print("\n4. Simulating frontend camelCase conversion:")
print("-" * 80)

def to_camel_case(obj):
    if isinstance(obj, dict):
        return {
            key.replace('_', '').replace(key[0], key[0].lower()) if '_' in key 
            else ''.join(word.capitalize() if i > 0 else word for i, word in enumerate(key.split('_')))
            if '_' in key else key: to_camel_case(value)
            for key, value in obj.items()
        }
    elif isinstance(obj, list):
        return [to_camel_case(item) for item in obj]
    return obj

# Proper camelCase conversion
def proper_camel_case(text):
    parts = text.split('_')
    return parts[0] + ''.join(word.capitalize() for word in parts[1:])

for i, patient in enumerate(data['patients'], 1):
    camel_name = proper_camel_case('full_name')
    print(f"\nPatient {i}:")
    print(f"  Original key: 'full_name'")
    print(f"  CamelCase key: '{camel_name}'")
    print(f"  Value: '{patient['full_name']}'")
    
    # What frontend would see
    frontend_patient = {proper_camel_case(k): v for k, v in patient.items()}
    print(f"  Frontend sees fullName: '{frontend_patient.get('fullName', 'KEY NOT FOUND')}'")

# Step 5: Check if it's a timing issue
print("\n5. Checking database directly:")
print("-" * 80)

import sqlite3
conn = sqlite3.connect('depression-analysis-crm/backend/depression_crm.db')
cursor = conn.cursor()
cursor.execute("SELECT id, full_name, age FROM patients LIMIT 4")
rows = cursor.fetchall()

for i, row in enumerate(rows, 1):
    print(f"\nPatient {i} (from database):")
    print(f"  ID: {row[0]}")
    print(f"  full_name (encrypted): {row[1][:50]}..." if len(row[1]) > 50 else f"  full_name: '{row[1]}'")
    print(f"  Length: {len(row[1])}")
    print(f"  Status: {'✓ Has data' if row[1] else '❌ EMPTY'}")

conn.close()

print("\n" + "=" * 80)
print("DIAGNOSIS:")
print("=" * 80)

if all(p['full_name'] for p in data['patients']):
    print("✓ API is returning patient names correctly")
    print("✓ Issue is likely in frontend code or browser cache")
    print("\nRECOMMENDATIONS:")
    print("1. Clear browser cache (Ctrl+Shift+Delete)")
    print("2. Hard refresh (Ctrl+Shift+R)")
    print("3. Check browser console for errors (F12)")
    print("4. Restart frontend: cd frontend && npm start")
else:
    print("❌ API is returning EMPTY names")
    print("❌ Backend needs to be restarted")
    print("\nRECOMMENDATIONS:")
    print("1. Restart backend: cd backend && python -m uvicorn app.main:app --reload")
    print("2. Then clear browser cache")

print("=" * 80)
