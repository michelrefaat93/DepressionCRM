import requests

# Login
r = requests.post('http://localhost:8000/api/v1/auth/login', 
                  json={'email':'testuser@example.com','password':'TestPass123!'})
token = r.json()['access_token']

# Get patients
p = requests.get('http://localhost:8000/api/v1/patients/', 
                 headers={'Authorization': f'Bearer {token}'})
patients = p.json()['patients']

print(f"Found {len(patients)} patients:")
for pt in patients:
    print(f"  - {pt['full_name']} (Age: {pt['age']})")
