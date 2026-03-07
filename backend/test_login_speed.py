import requests
import time

url = "http://localhost:8000/api/v1/auth/login"
data = {
    "email": "admin@test.com",
    "password": "Admin123!"
}

print("Testing login speed...")
print("=" * 50)

# Test 5 times
times = []
for i in range(5):
    start = time.time()
    response = requests.post(url, json=data)
    end = time.time()
    elapsed = (end - start) * 1000  # Convert to milliseconds
    times.append(elapsed)
    
    status = "✓" if response.status_code == 200 else "✗"
    print(f"Attempt {i+1}: {status} {elapsed:.0f}ms (Status: {response.status_code})")

print("=" * 50)
print(f"Average: {sum(times)/len(times):.0f}ms")
print(f"Min: {min(times):.0f}ms")
print(f"Max: {max(times):.0f}ms")
