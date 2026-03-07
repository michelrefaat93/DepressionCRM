import requests
import json

# Test the patients API
url = "http://localhost:8000/api/v1/patients/?page=1&page_size=5"

# You'll need to get a valid token first
# For now, let's just see the structure
try:
    response = requests.get(url)
    print(f"Status Code: {response.status_code}")
    print(f"Response Headers: {dict(response.headers)}")
    print(f"\nResponse Body:")
    if response.status_code == 200:
        data = response.json()
        print(json.dumps(data, indent=2))
    else:
        print(response.text)
except Exception as e:
    print(f"Error: {e}")
