# Quick Start Guide - Depression Analysis CRM

## Current Status
✅ Backend: Running on http://localhost:8000 (Process 29)
✅ Frontend: Running on http://localhost:3000 (Process 22)

## Test Credentials
- **Email**: test@example.com
- **Password**: TestPassword123!
- **Role**: DOCTOR

## How to Use the Application

### 1. Open the Application
Open your browser and go to: **http://localhost:3000**

### 2. Login
1. You should see a login page
2. Enter the credentials above
3. Click "Login"

### 3. If Login Fails
The most common issue is that tokens aren't being stored properly. Here's how to debug:

**Open Browser DevTools (F12)**:
1. Go to **Console** tab - check for errors
2. Go to **Network** tab - look for the `/auth/login` request
3. Go to **Application** tab → **Local Storage** → http://localhost:3000
   - Check if `accessToken`, `refreshToken`, and `user` are stored

### 4. Common Issues and Fixes

#### Issue: "Failed to fetch" or CORS errors
**Solution**: Backend might have crashed. Restart it:
```powershell
cd depression-analysis-crm
powershell -ExecutionPolicy Bypass -File start-backend.ps1
```

#### Issue: 401 Unauthorized on /patients
**Solution**: Token not being sent. Check:
1. Is `accessToken` in localStorage?
2. Open Network tab, click on the failed request
3. Check if `Authorization: Bearer <token>` header is present

#### Issue: Login succeeds but dashboard shows errors
**Solution**: This is expected if there are no patients yet. The app is working correctly.

## What's Been Fixed

### 1. CORS Configuration
- ✅ Backend CORS properly configured for http://localhost:3000
- ✅ OPTIONS requests bypass authentication (CORS preflight)
- ✅ All endpoints return proper CORS headers

### 2. Pydantic v2 Compatibility
- ✅ Updated validators to use `@field_validator`
- ✅ Fixed ALLOWED_ORIGINS parsing

### 3. RBAC Middleware
- ✅ OPTIONS requests now bypass authentication
- ✅ Prevents 401 errors on CORS preflight

### 4. Frontend Response Transformation
- ✅ API snake_case → Frontend camelCase conversion
- ✅ Token storage in localStorage
- ✅ Proper error handling

## Testing the API Directly

You can test the API using PowerShell:

### Test Login
```powershell
$body = @{email="test@example.com"; password="TestPassword123!"} | ConvertTo-Json
$headers = @{"Content-Type"="application/json"}
$response = Invoke-WebRequest -Uri "http://localhost:8000/api/v1/auth/login" -Method POST -Body $body -Headers $headers
$response.Content | ConvertFrom-Json
```

### Test with Token
```powershell
# First login and get token
$body = @{email="test@example.com"; password="TestPassword123!"} | ConvertTo-Json
$response = Invoke-WebRequest -Uri "http://localhost:8000/api/v1/auth/login" -Method POST -Body $body -Headers @{"Content-Type"="application/json"}
$data = $response.Content | ConvertFrom-Json
$token = $data.access_token

# Then use token to access protected endpoint
$headers = @{"Authorization"="Bearer $token"; "Content-Type"="application/json"}
Invoke-WebRequest -Uri "http://localhost:8000/api/v1/auth/me" -Headers $headers
```

## Next Steps

1. **Login** to the application at http://localhost:3000
2. **Add a Patient** - Click "Patients" → "Add Patient"
3. **Run Analysis** - Select a patient and run text or voice analysis
4. **View Reports** - Check the reports section

## If Something Goes Wrong

### Restart Everything
```powershell
# Stop all processes (if needed)
# Then restart:

# Start Backend
cd depression-analysis-crm
powershell -ExecutionPolicy Bypass -File start-backend.ps1

# Start Frontend (in another terminal)
cd depression-analysis-crm
powershell -ExecutionPolicy Bypass -File start-frontend.ps1
```

### Check Logs
Backend logs are visible in the terminal where you started the backend.
Frontend logs are in the browser console (F12 → Console).

### Clear Browser Data
If login issues persist:
1. Open DevTools (F12)
2. Application tab → Clear storage
3. Refresh the page
4. Try logging in again

## Support

If you continue to have issues:
1. Check the browser console for errors
2. Check the backend terminal for errors
3. Verify both servers are running
4. Try the PowerShell API tests above to verify the backend works
