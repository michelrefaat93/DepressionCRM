# Development Guide - Depression Analysis CRM

## Quick Start

1. **Verify Setup**:
   ```bash
   python setup_check.py
   ```

2. **Create Environment File**:
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   ```

3. **Install Dependencies** (if not using Docker):
   ```bash
   # Backend
   cd backend
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   
   # Frontend
   cd ../frontend
   npm install
   ```

4. **Start Development Environment**:
   ```bash
   # With Docker (recommended)
   docker-compose up -d
   
   # Or manually
   # Terminal 1: Backend
   cd backend && uvicorn app.main:app --reload
   
   # Terminal 2: Frontend
   cd frontend && npm start
   ```

## Project Structure

```
depression-analysis-crm/
├── backend/                    # Python FastAPI backend
│   ├── app/
│   │   ├── main.py            # FastAPI application entry point
│   │   ├── core/              # Core functionality
│   │   │   ├── config.py      # Configuration settings
│   │   │   ├── security.py    # Security & encryption
│   │   │   └── database.py    # Database management
│   │   ├── api/               # API endpoints
│   │   ├── models/            # Database models
│   │   ├── services/          # Business logic
│   │   └── tests/             # Backend tests
│   ├── requirements.txt       # Python dependencies
│   └── Dockerfile            # Backend container
├── frontend/                  # React TypeScript frontend
│   ├── src/
│   │   ├── App.tsx           # Main React component
│   │   ├── components/       # Reusable components
│   │   ├── pages/            # Page components
│   │   ├── services/         # API services
│   │   └── utils/            # Utility functions
│   ├── package.json          # Node.js dependencies
│   └── Dockerfile           # Frontend container
├── docker/                   # Docker configurations
├── docs/                     # Documentation
├── docker-compose.yml        # Multi-service orchestration
├── Makefile                  # Development commands
└── .env.example             # Environment template
```

## Development Workflow

### 1. Task-Based Development
- Each feature follows the task list in `.kiro/specs/depression-analysis-crm/tasks.md`
- Mark tasks as in-progress/completed using the task status system
- Follow the incremental development approach

### 2. Code Quality Standards
- **Backend**: Black formatting, isort imports, flake8 linting, mypy type checking
- **Frontend**: ESLint, Prettier, TypeScript strict mode
- **Testing**: Property-based testing with Hypothesis (backend), Jest/RTL (frontend)

### 3. Security Requirements
- All sensitive data encrypted with AES-256
- Argon2 password hashing
- JWT tokens with proper expiration
- Comprehensive audit logging
- HIPAA compliance measures

### 4. AI Model Development
- Models stored in `backend/models/`
- Separate CNN-LSTM architectures for text and voice
- GPU acceleration with CPU fallback
- Model versioning and rollback support

## API Development

### Authentication Endpoints
```
POST /api/v1/auth/login       # User login
POST /api/v1/auth/register    # User registration
POST /api/v1/auth/refresh     # Token refresh
POST /api/v1/auth/logout      # User logout
```

### Patient Management
```
GET    /api/v1/patients       # List patients
POST   /api/v1/patients       # Create patient
GET    /api/v1/patients/{id}  # Get patient details
PUT    /api/v1/patients/{id}  # Update patient
DELETE /api/v1/patients/{id}  # Delete patient
```

### Analysis Endpoints
```
POST /api/v1/text-analysis/analyze    # Analyze text
POST /api/v1/voice-analysis/analyze   # Analyze voice
GET  /api/v1/analyses/{id}            # Get analysis results
```

## Database Schema

### Core Tables
- `users` - User authentication and roles
- `patients` - Patient information (encrypted)
- `text_analyses` - Text analysis results
- `voice_analyses` - Voice analysis results
- `audit_logs` - Security audit trail
- `model_versions` - AI model tracking

### Encryption Strategy
- Sensitive fields encrypted at application level
- Database-level encryption for additional security
- Separate encryption keys for different data types

## Testing Strategy

### Backend Testing
```bash
# Unit tests
pytest app/tests/

# Property-based tests
pytest app/tests/property/

# Coverage report
pytest --cov=app --cov-report=html
```

### Frontend Testing
```bash
# Unit tests
npm test

# Coverage
npm test -- --coverage

# E2E tests (when implemented)
npm run test:e2e
```

### Property-Based Testing
- Text preprocessing consistency
- Voice feature extraction validation
- Encryption round-trip verification
- Database integrity checks
- Authentication security properties

## Deployment

### Development
```bash
docker-compose up -d
```

### Production
```bash
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### Environment Variables
Key variables to configure in `.env`:
- `SECRET_KEY` - JWT signing key (32+ chars)
- `ENCRYPTION_KEY` - Data encryption key (32+ chars)
- `DATABASE_URL` - PostgreSQL connection string
- `REDIS_URL` - Redis connection string

## Monitoring & Logging

### Health Checks
- Backend: `GET /health`
- Frontend: `GET /health`
- Database: Built-in PostgreSQL health checks

### Logging
- Structured JSON logging with structlog
- Comprehensive audit trail for HIPAA compliance
- Security event monitoring and alerting

### Metrics
- API response times
- Model inference performance
- Database query performance
- User activity patterns

## Security Considerations

### Data Protection
- AES-256 encryption for data at rest
- TLS 1.3 for data in transit
- Secure key management
- Regular security audits

### Access Control
- Role-based permissions (Admin/Doctor/Researcher)
- Principle of least privilege
- Session timeout and management
- Rate limiting and DDoS protection

### Compliance
- HIPAA-compliant data handling
- GDPR right to deletion
- Comprehensive audit logging
- Data anonymization for research

## Troubleshooting

### Common Issues

1. **Database Connection Errors**
   - Check PostgreSQL is running
   - Verify DATABASE_URL in .env
   - Check network connectivity

2. **Model Loading Failures**
   - Ensure model files exist in models/
   - Check GPU/CPU configuration
   - Verify PyTorch installation

3. **Frontend Build Errors**
   - Clear node_modules and reinstall
   - Check Node.js version compatibility
   - Verify TypeScript configuration

### Debug Mode
Set `DEBUG=true` in .env for:
- Detailed error messages
- SQL query logging
- Enhanced API documentation
- Development-friendly settings

## Contributing

1. Follow the task-based development workflow
2. Write tests for all new functionality
3. Ensure security compliance
4. Update documentation
5. Follow code quality standards

For questions or issues, refer to the specification documents in `.kiro/specs/depression-analysis-crm/`.