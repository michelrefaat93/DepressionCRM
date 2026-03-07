#!/bin/bash

# Production Deployment Script for Depression Analysis CRM
# This script handles the deployment of the application to production

set -e

echo "========================================="
echo "Depression Analysis CRM - Deployment"
echo "========================================="

# Check if .env.production exists
if [ ! -f .env.production ]; then
    echo "Error: .env.production file not found!"
    echo "Please copy .env.production.example to .env.production and configure it."
    exit 1
fi

# Load environment variables
export $(cat .env.production | grep -v '^#' | xargs)

# Confirm deployment
echo ""
echo "You are about to deploy to PRODUCTION environment."
echo "Domain: ${DOMAIN_NAME}"
read -p "Are you sure you want to continue? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Deployment cancelled."
    exit 0
fi

echo ""
echo "Step 1: Pulling latest code..."
git pull origin main

echo ""
echo "Step 2: Building Docker images..."
docker-compose -f docker-compose.prod.yml build --no-cache

echo ""
echo "Step 3: Running database migrations..."
docker-compose -f docker-compose.prod.yml run --rm backend alembic upgrade head

echo ""
echo "Step 4: Starting services..."
docker-compose -f docker-compose.prod.yml up -d

echo ""
echo "Step 5: Waiting for services to be healthy..."
sleep 10

# Check service health
echo "Checking backend health..."
docker-compose -f docker-compose.prod.yml exec -T backend curl -f http://localhost:8000/health || {
    echo "Backend health check failed!"
    exit 1
}

echo "Checking frontend health..."
docker-compose -f docker-compose.prod.yml exec -T frontend curl -f http://localhost:8080/health || {
    echo "Frontend health check failed!"
    exit 1
}

echo ""
echo "Step 6: Cleaning up old images..."
docker image prune -f

echo ""
echo "========================================="
echo "Deployment completed successfully!"
echo "========================================="
echo ""
echo "Application is now running at: https://${DOMAIN_NAME}"
echo ""
echo "To view logs:"
echo "  docker-compose -f docker-compose.prod.yml logs -f"
echo ""
echo "To stop services:"
echo "  docker-compose -f docker-compose.prod.yml down"
echo ""
