import requests

# Test text analysis endpoint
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
    
    # Test text analysis
    headers = {"Authorization": f"Bearer {token}"}
    analysis_data = {
        "patient_id": "1264b880-f635-494a-8d40-786046f5ba3c",  # Use a real patient ID
        "text": "I feel sad and hopeless. Nothing brings me joy anymore. I can't sleep at night and I have no energy during the day. Everything feels meaningless."
    }
    
    print("\nCreating text analysis...")
    analysis_response = requests.post(
        f"{base_url}/api/v1/analyses/text",
        json=analysis_data,
        headers=headers
    )
    print(f"Text Analysis Status: {analysis_response.status_code}")
    
    if analysis_response.status_code == 200:
        data = analysis_response.json()
        print(f"Success!")
        print(f"Depression Score: {data.get('depression_score')}")
        print(f"Severity Level: {data.get('severity_level')}")
    else:
        print(f"Error: {analysis_response.text}")
else:
    print(f"Login failed: {login_response.text}")
