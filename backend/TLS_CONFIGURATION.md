# TLS 1.3 Configuration Guide

## Overview

This document provides guidance for configuring TLS 1.3 for the Depression Analysis CRM system to ensure all data in transit is encrypted according to HIPAA requirements.

## Requirements

- TLS 1.3 or higher for all API communications
- Strong cipher suites
- Valid SSL/TLS certificates
- HSTS (HTTP Strict Transport Security) headers

## Production Configuration

### 1. SSL/TLS Certificate Setup

#### Option A: Let's Encrypt (Recommended for Production)

```bash
# Install certbot
sudo apt-get update
sudo apt-get install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d your-domain.com -d www.your-domain.com

# Auto-renewal
sudo certbot renew --dry-run
```

#### Option B: Self-Signed Certificate (Development Only)

```bash
# Generate self-signed certificate
openssl req -x509 -newkey rsa:4096 -keyout key.pem -out cert.pem -days 365 -nodes
```

### 2. FastAPI/Uvicorn Configuration

#### Update main.py

```python
import uvicorn
from fastapi import FastAPI

app = FastAPI()

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=443,
        ssl_keyfile="./key.pem",
        ssl_certfile="./cert.pem",
        ssl_version=3,  # TLS 1.3
        ssl_cert_reqs=2,  # CERT_REQUIRED
        ssl_ciphers="TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256:TLS_AES_128_GCM_SHA256"
    )
```

### 3. Nginx Reverse Proxy Configuration

Create `/etc/nginx/sites-available/depression-crm`:

```nginx
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # TLS 1.3 Configuration
    ssl_protocols TLSv1.3;
    ssl_prefer_server_ciphers off;
    
    # Strong cipher suites for TLS 1.3
    ssl_ciphers 'TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256:TLS_AES_128_GCM_SHA256';
    
    # SSL Certificate
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    
    # SSL Session Configuration
    ssl_session_timeout 1d;
    ssl_session_cache shared:SSL:50m;
    ssl_session_tickets off;
    
    # OCSP Stapling
    ssl_stapling on;
    ssl_stapling_verify on;
    ssl_trusted_certificate /etc/letsencrypt/live/your-domain.com/chain.pem;
    
    # Security Headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    
    # Proxy to FastAPI
    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# Redirect HTTP to HTTPS
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}
```

Enable the site:

```bash
sudo ln -s /etc/nginx/sites-available/depression-crm /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 4. Docker Configuration

#### docker-compose.yml

```yaml
version: '3.8'

services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      - TLS_ENABLED=true
      - TLS_CERT_PATH=/certs/cert.pem
      - TLS_KEY_PATH=/certs/key.pem
    volumes:
      - ./certs:/certs:ro
    networks:
      - secure-network

  nginx:
    image: nginx:latest
    ports:
      - "443:443"
      - "80:80"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
      - /etc/letsencrypt:/etc/letsencrypt:ro
    depends_on:
      - backend
    networks:
      - secure-network

networks:
  secure-network:
    driver: bridge
```

## Security Headers

### FastAPI Middleware

Add to `main.py`:

```python
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.cors import CORSMiddleware

# Security headers middleware
@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-domain.com"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# Trusted host middleware
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["your-domain.com", "www.your-domain.com"]
)
```

## Testing TLS Configuration

### 1. Test TLS Version

```bash
# Using OpenSSL
openssl s_client -connect your-domain.com:443 -tls1_3

# Using curl
curl -v --tlsv1.3 https://your-domain.com
```

### 2. SSL Labs Test

Visit: https://www.ssllabs.com/ssltest/analyze.html?d=your-domain.com

Target: A+ rating

### 3. Test Security Headers

```bash
curl -I https://your-domain.com
```

Expected headers:
- `Strict-Transport-Security`
- `X-Content-Type-Options`
- `X-Frame-Options`
- `X-XSS-Protection`

## Certificate Renewal

### Automatic Renewal (Let's Encrypt)

```bash
# Add to crontab
0 0 * * * certbot renew --quiet --post-hook "systemctl reload nginx"
```

### Manual Renewal

```bash
sudo certbot renew
sudo systemctl reload nginx
```

## Monitoring

### Certificate Expiry Monitoring

```python
import ssl
import socket
from datetime import datetime

def check_certificate_expiry(hostname, port=443):
    context = ssl.create_default_context()
    with socket.create_connection((hostname, port)) as sock:
        with context.wrap_socket(sock, server_hostname=hostname) as ssock:
            cert = ssock.getpeercert()
            expiry_date = datetime.strptime(cert['notAfter'], '%b %d %H:%M:%S %Y %Z')
            days_remaining = (expiry_date - datetime.now()).days
            return days_remaining

# Alert if certificate expires in less than 30 days
days = check_certificate_expiry('your-domain.com')
if days < 30:
    print(f"WARNING: Certificate expires in {days} days!")
```

## Compliance Checklist

- [ ] TLS 1.3 enabled
- [ ] Strong cipher suites configured
- [ ] Valid SSL/TLS certificate installed
- [ ] HSTS header configured
- [ ] HTTP to HTTPS redirect enabled
- [ ] Security headers configured
- [ ] Certificate auto-renewal configured
- [ ] Certificate expiry monitoring enabled
- [ ] SSL Labs A+ rating achieved
- [ ] All API endpoints use HTTPS

## Troubleshooting

### Common Issues

1. **Certificate not trusted**
   - Ensure certificate chain is complete
   - Check intermediate certificates

2. **TLS handshake failure**
   - Verify TLS 1.3 support on client
   - Check cipher suite compatibility

3. **Mixed content warnings**
   - Ensure all resources load over HTTPS
   - Update hardcoded HTTP URLs

### Debug Commands

```bash
# Check certificate
openssl x509 -in cert.pem -text -noout

# Test TLS connection
openssl s_client -connect localhost:443 -showcerts

# Check Nginx configuration
sudo nginx -t

# View Nginx error logs
sudo tail -f /var/log/nginx/error.log
```

## References

- [TLS 1.3 RFC 8446](https://tools.ietf.org/html/rfc8446)
- [Mozilla SSL Configuration Generator](https://ssl-config.mozilla.org/)
- [OWASP TLS Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Protection_Cheat_Sheet.html)
- [HIPAA Security Rule](https://www.hhs.gov/hipaa/for-professionals/security/index.html)
