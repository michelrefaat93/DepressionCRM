# Depression Analysis CRM - Development Makefile

.PHONY: help setup start stop clean test lint format build deploy

# Default target
help:
	@echo "Depression Analysis CRM - Available Commands:"
	@echo ""
	@echo "Setup Commands:"
	@echo "  setup          - Initial project setup (install dependencies, create .env)"
	@echo "  setup-backend  - Setup Python backend environment"
	@echo "  setup-frontend - Setup Node.js frontend environment"
	@echo ""
	@echo "Development Commands:"
	@echo "  start          - Start all services with Docker Compose"
	@echo "  start-dev      - Start services in development mode"
	@echo "  stop           - Stop all services"
	@echo "  restart        - Restart all services"
	@echo ""
	@echo "Database Commands:"
	@echo "  db-migrate     - Run database migrations"
	@echo "  db-reset       - Reset database (WARNING: destroys data)"
	@echo "  db-backup      - Create database backup"
	@echo ""
	@echo "Testing Commands:"
	@echo "  test           - Run all tests"
	@echo "  test-backend   - Run backend tests"
	@echo "  test-frontend  - Run frontend tests"
	@echo "  test-coverage  - Run tests with coverage report"
	@echo ""
	@echo "Code Quality Commands:"
	@echo "  lint           - Run linting for all code"
	@echo "  format         - Format all code"
	@echo "  type-check     - Run TypeScript type checking"
	@echo ""
	@echo "Build Commands:"
	@echo "  build          - Build all services for production"
	@echo "  build-backend  - Build backend Docker image"
	@echo "  build-frontend - Build frontend Docker image"
	@echo ""
	@echo "Deployment Commands:"
	@echo "  deploy-dev     - Deploy to development environment"
	@echo "  deploy-prod    - Deploy to production environment"
	@echo ""
	@echo "Utility Commands:"
	@echo "  logs           - View logs from all services"
	@echo "  clean          - Clean up Docker containers and volumes"
	@echo "  health         - Check health of all services"

# Setup Commands
setup: setup-env setup-backend setup-frontend
	@echo "✅ Project setup complete!"
	@echo "Run 'make start' to start the development environment"

setup-env:
	@echo "🔧 Setting up environment configuration..."
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "📝 Created .env file from .env.example"; \
		echo "⚠️  Please update the values in .env before starting services"; \
	else \
		echo "✅ .env file already exists"; \
	fi

setup-backend:
	@echo "🐍 Setting up Python backend..."
	cd backend && python -m venv venv
	cd backend && source venv/bin/activate && pip install --upgrade pip
	cd backend && source venv/bin/activate && pip install -r requirements.txt
	@echo "✅ Backend setup complete"

setup-frontend:
	@echo "⚛️  Setting up React frontend..."
	cd frontend && npm install
	@echo "✅ Frontend setup complete"

# Development Commands
start:
	@echo "🚀 Starting Depression Analysis CRM..."
	docker-compose up -d
	@echo "✅ Services started!"
	@echo "🌐 Frontend: http://localhost:3000"
	@echo "🔧 Backend API: http://localhost:8000"
	@echo "📊 API Docs: http://localhost:8000/docs"

start-dev:
	@echo "🚀 Starting in development mode..."
	docker-compose -f docker-compose.yml -f docker-compose.dev.yml up

stop:
	@echo "🛑 Stopping all services..."
	docker-compose down

restart: stop start

# Database Commands
db-migrate:
	@echo "🗄️  Running database migrations..."
	docker-compose exec backend alembic upgrade head

db-reset:
	@echo "⚠️  Resetting database (this will destroy all data)..."
	@read -p "Are you sure? [y/N] " -n 1 -r; \
	if [[ $$REPLY =~ ^[Yy]$$ ]]; then \
		docker-compose down -v; \
		docker-compose up -d postgres; \
		sleep 5; \
		docker-compose exec backend alembic upgrade head; \
	fi

db-backup:
	@echo "💾 Creating database backup..."
	mkdir -p backups
	docker-compose exec postgres pg_dump -U postgres depression_crm > backups/backup_$(shell date +%Y%m%d_%H%M%S).sql
	@echo "✅ Backup created in backups/ directory"

# Testing Commands
test: test-backend test-frontend

test-backend:
	@echo "🧪 Running backend tests..."
	docker-compose exec backend pytest -v

test-frontend:
	@echo "🧪 Running frontend tests..."
	cd frontend && npm test -- --coverage --watchAll=false

test-coverage:
	@echo "📊 Running tests with coverage..."
	docker-compose exec backend pytest --cov=app --cov-report=html
	cd frontend && npm test -- --coverage --watchAll=false

# Code Quality Commands
lint:
	@echo "🔍 Running linting..."
	docker-compose exec backend flake8 app/
	docker-compose exec backend mypy app/
	cd frontend && npm run lint

format:
	@echo "✨ Formatting code..."
	docker-compose exec backend black app/
	docker-compose exec backend isort app/
	cd frontend && npm run format

type-check:
	@echo "🔍 Running TypeScript type checking..."
	cd frontend && npm run type-check

# Build Commands
build: build-backend build-frontend

build-backend:
	@echo "🐳 Building backend Docker image..."
	docker build -t depression-crm-backend ./backend

build-frontend:
	@echo "🐳 Building frontend Docker image..."
	docker build -t depression-crm-frontend ./frontend

# Production Build
build-prod:
	@echo "🏗️  Building for production..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml build

# Deployment Commands
deploy-dev:
	@echo "🚀 Deploying to development environment..."
	docker-compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build

deploy-prod:
	@echo "🚀 Deploying to production environment..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# Utility Commands
logs:
	@echo "📋 Viewing logs from all services..."
	docker-compose logs -f

logs-backend:
	@echo "📋 Viewing backend logs..."
	docker-compose logs -f backend

logs-frontend:
	@echo "📋 Viewing frontend logs..."
	docker-compose logs -f frontend

logs-db:
	@echo "📋 Viewing database logs..."
	docker-compose logs -f postgres

health:
	@echo "🏥 Checking service health..."
	@echo "Backend API:"
	@curl -s http://localhost:8000/health | jq . || echo "❌ Backend not responding"
	@echo ""
	@echo "Frontend:"
	@curl -s http://localhost:3000 > /dev/null && echo "✅ Frontend responding" || echo "❌ Frontend not responding"
	@echo ""
	@echo "Database:"
	@docker-compose exec postgres pg_isready -U postgres && echo "✅ Database responding" || echo "❌ Database not responding"

clean:
	@echo "🧹 Cleaning up Docker resources..."
	docker-compose down -v --remove-orphans
	docker system prune -f
	docker volume prune -f

# Development helpers
shell-backend:
	@echo "🐚 Opening backend shell..."
	docker-compose exec backend bash

shell-db:
	@echo "🐚 Opening database shell..."
	docker-compose exec postgres psql -U postgres -d depression_crm

install-hooks:
	@echo "🪝 Installing git hooks..."
	cd frontend && npx husky install

# Security Commands
security-scan:
	@echo "🔒 Running security scans..."
	cd backend && safety check
	cd frontend && npm audit

update-deps:
	@echo "📦 Updating dependencies..."
	cd backend && pip-review --local --auto
	cd frontend && npm update

# Documentation
docs:
	@echo "📚 Generating documentation..."
	@echo "API documentation available at: http://localhost:8000/docs"
	@echo "ReDoc documentation available at: http://localhost:8000/redoc"