# Deployment Guide - Depression Analysis CRM

This guide covers deploying the Depression Analysis CRM to a production environment.

## Prerequisites

- Docker and Docker Compose installed
- Domain name configured with DNS pointing to your server
- SSL certificates (Let's Encrypt recommended)
- Minimum server requirements:
  - 4 CPU cores
  - 8GB RAM
  - 50GB storage
  - Ubuntu 20.04+ or similar Linux distribution

## Quick Start

### 1. Clone the Repository

```bash
git clone <repository-url>
cd depression-analysis-crm
```

### 2. Configure Environment Variables

```bash
cp .env.production.example .env.production
nano .env.production
```

Update all values marked with `CHANGE_ME` and configure your domain settings.

### 3. SSL Certificates

#### Option A: Let's Encrypt (Recommended)

```bash
# Install certbot
sudo apt-get update
sudo apt-get install certbot

# Obtain certificates
sudo certbot certonly --standalone -d your-domain.com -d www.your-domain.com

# Copy certificates to project
sudo cp /etc/letsencrypt/live/your-domain.com/fullchain.pem docker/nginx/ssl/
sudo cp /etc/letsencrypt/live/your-domain.com/privkey.pem docker/nginx/ssl/
```

#### Option B: Self-Signed (Development/Testing Only)

```bash
mkdir -p docker/nginx/ssl
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout docker/nginx/ssl/privkey.pem \
  -out docker/nginx/ssl/fullchain.pem
```

### 4. Deploy

```bash
chmod +x deploy.sh
./deploy.sh
```

## Manual Deployment Steps

### 1. Build Images

```bash
docker-compose -f docker-compose.prod.yml build
```

### 2. Run Database Migrations

```bash
docker-compose -f docker-compose.prod.yml run --rm backend alembic upgrade head
```

### 3. Start Services

```bash
docker-compose -f docker-compose.prod.yml up -d
```

### 4. Verify Deployment

```bash
# Check service status
docker-compose -f docker-compose.prod.yml ps

# Check logs
docker-compose -f docker-compose.prod.yml logs -f

# Test health endpoints
curl https://your-domain.com/health
curl https://your-domain.com/api/health
```

## Configuration

### Environment Variables

Key environment variables to configure:

- `POSTGRES_PASSWORD`: Strong database password
- `REDIS_PASSWORD`: Strong Redis password
- `SECRET_KEY`: Application secret key (min 32 characters)
- `JWT_SECRET_KEY`: JWT signing key
- `ALLOWED_ORIGINS`: Comma-separated list of allowed origins
- `DOMAIN_NAME`: Your domain name
- `REACT_APP_API_URL`: Full API URL

### Security Headers

Security headers are configured in:
- `frontend/nginx.conf` - Frontend security headers
- `docker/nginx/prod.conf` - Production reverse proxy headers

### SSL/TLS Configuration

TLS 1.2 and 1.3 are enabled with strong cipher suites. Configuration is in `docker/nginx/prod.conf`.

## Monitoring

### Health Checks

- Frontend: `https://your-domain.com/health`
- Backend: `https://your-domain.com/api/health`
- Database: Automatic health checks in Docker Compose

### Logs

```bash
# All services
docker-compose -f docker-compose.prod.yml logs -f

# Specific service
docker-compose -f docker-compose.prod.yml logs -f backend
docker-compose -f docker-compose.prod.yml logs -f frontend

# Nginx logs
docker-compose -f docker-compose.prod.yml exec nginx tail -f /var/log/nginx/access.log
docker-compose -f docker-compose.prod.yml exec nginx tail -f /var/log/nginx/error.log
```

### Resource Monitoring

```bash
# Container stats
docker stats

# Disk usage
docker system df
```

## Backup and Recovery

### Database Backup

```bash
# Create backup
docker-compose -f docker-compose.prod.yml exec postgres pg_dump -U postgres depression_crm > backup_$(date +%Y%m%d_%H%M%S).sql

# Restore backup
docker-compose -f docker-compose.prod.yml exec -T postgres psql -U postgres depression_crm < backup_file.sql
```

### Volume Backup

```bash
# Backup all volumes
docker run --rm -v depression-analysis-crm_postgres_data_prod:/data -v $(pwd):/backup alpine tar czf /backup/postgres_backup.tar.gz /data
```

## Scaling

### Horizontal Scaling

To scale backend services:

```bash
docker-compose -f docker-compose.prod.yml up -d --scale backend=3
```

Update nginx upstream configuration to include all backend instances.

### Vertical Scaling

Adjust resource limits in `docker-compose.prod.yml`:

```yaml
deploy:
  resources:
    limits:
      cpus: '4'
      memory: 8G
```

## Troubleshooting

### Services Won't Start

```bash
# Check logs
docker-compose -f docker-compose.prod.yml logs

# Check service health
docker-compose -f docker-compose.prod.yml ps
```

### Database Connection Issues

```bash
# Check database is running
docker-compose -f docker-compose.prod.yml exec postgres pg_isready

# Check connection from backend
docker-compose -f docker-compose.prod.yml exec backend python -c "from app.database import engine; print(engine.connect())"
```

### SSL Certificate Issues

```bash
# Verify certificates
openssl x509 -in docker/nginx/ssl/fullchain.pem -text -noout

# Test SSL configuration
docker-compose -f docker-compose.prod.yml exec nginx nginx -t
```

## Maintenance

### Update Application

```bash
git pull origin main
./deploy.sh
```

### Update Dependencies

```bash
# Backend
docker-compose -f docker-compose.prod.yml exec backend pip install -r requirements.txt

# Frontend
docker-compose -f docker-compose.prod.yml exec frontend npm update
```

### Restart Services

```bash
# All services
docker-compose -f docker-compose.prod.yml restart

# Specific service
docker-compose -f docker-compose.prod.yml restart backend
```

### Stop Services

```bash
docker-compose -f docker-compose.prod.yml down
```

### Clean Up

```bash
# Remove stopped containers
docker-compose -f docker-compose.prod.yml down

# Remove volumes (WARNING: This deletes all data!)
docker-compose -f docker-compose.prod.yml down -v

# Clean up unused images
docker image prune -a
```

## Security Best Practices

1. **Keep secrets secure**: Never commit `.env.production` to version control
2. **Regular updates**: Keep Docker images and dependencies updated
3. **SSL certificates**: Renew Let's Encrypt certificates every 90 days
4. **Firewall**: Configure firewall to only allow ports 80, 443, and SSH
5. **Backups**: Automate daily database backups
6. **Monitoring**: Set up monitoring and alerting for production issues
7. **Access control**: Limit SSH access and use key-based authentication
8. **Audit logs**: Regularly review application and system logs

## Support

For issues or questions:
- Check logs: `docker-compose -f docker-compose.prod.yml logs`
- Review documentation in `/docs`
- Contact system administrator

## License

[Your License Here]
