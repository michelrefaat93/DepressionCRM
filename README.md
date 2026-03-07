# Depression Analysis CRM

A comprehensive HIPAA-compliant Customer Relationship Management system for mental health professionals, featuring AI-powered depression analysis through text and voice inputs using CNN-LSTM deep learning models.

## 🌟 Features

### Core Functionality
- **Patient Management**: Complete CRUD operations with HIPAA-compliant data handling
- **Text Analysis**: AI-powered depression detection from text input (20-150 words)
- **Voice Analysis**: Depression assessment from voice recordings using acoustic features
- **Real-time Dashboard**: Analytics and insights for mental health professionals
- **Audit Logging**: Comprehensive audit trails for compliance
- **Role-based Access Control**: Admin, Doctor, and Researcher roles

### AI/ML Features
- **CNN-LSTM Text Model**: Hybrid architecture for text-based depression detection
  - 7.6M parameters
  - Parallel CNN layers for n-gram feature extraction
  - Bidirectional LSTM for temporal modeling
  - Multi-head attention mechanism
  - Outputs: Depression score (0-100) + Severity classification

- **CNN-LSTM Voice Model**: Deep learning for voice-based depression analysis
  - 7.1M parameters
  - 2D CNN for acoustic feature extraction from mel spectrograms
  - Bidirectional LSTM for temporal speech patterns
  - Attention mechanism for important time steps
  - Outputs: Depression score (0-100) + Confidence

### Security & Compliance
- **HIPAA Compliant**: Field-level encryption for PHI
- **Secure Authentication**: JWT-based with refresh tokens
- **Audit Logging**: All PHI access tracked
- **Data Encryption**: AES-256 encryption for sensitive data
- **Password Security**: Argon2 hashing

## 🏗️ Architecture

### Backend (FastAPI + Python)
- **Framework**: FastAPI 0.104+
- **Database**: PostgreSQL with SQLAlchemy ORM
- **ML Framework**: PyTorch 2.5+
- **Authentication**: JWT tokens
- **API Documentation**: Auto-generated OpenAPI/Swagger

### Frontend (React + TypeScript)
- **Framework**: React 18 with TypeScript
- **UI Library**: Material-UI (MUI)
- **State Management**: React Context + Hooks
- **Routing**: React Router v6
- **HTTP Client**: Axios with interceptors

### Deep Learning Models
- **Text Model**: `backend/app/models/text_cnn_lstm.py`
- **Voice Model**: `backend/app/models/voice_model.py`
- **Training Scripts**: `backend/train_text_model.py`, `backend/train_voice_model.py`

## 📋 Prerequisites

- Python 3.12+
- Node.js 18+
- PostgreSQL 14+
- Git

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/yourusername/depression-analysis-crm.git
cd depression-analysis-crm
```

### 2. Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env with your database credentials

# Initialize database
python init_db.py

# Run backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend will be available at: http://localhost:8000

### 3. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Set up environment variables
cp .env.example .env
# Edit .env if needed

# Run frontend
npm start
```

Frontend will be available at: http://localhost:3000

### 4. Default Login Credentials

- **Email**: admin@test.com
- **Password**: Admin123!

## 🤖 Training Deep Learning Models

### Quick Training (Sample Data)

```bash
cd backend

# Train both models with sample data (quick mode)
python quick_train.py --quick

# Train only text model
python quick_train.py --model text --quick

# Train only voice model
python quick_train.py --model voice --quick
```

### Full Training with Custom Data

#### Text Model

Prepare CSV file:
```csv
text,depression_score,severity_level
"I feel great today",15.5,0
"Feeling a bit down",35.2,1
"I feel sad most days",62.8,2
"I feel hopeless",88.3,3
```

Train:
```bash
python train_text_model.py \
    --data_path data/your_text_data.csv \
    --epochs 50 \
    --batch_size 32
```

#### Voice Model

Prepare CSV manifest:
```csv
audio_path,depression_score
/path/to/audio1.wav,65.5
/path/to/audio2.wav,32.1
```

Train:
```bash
python train_voice_model.py \
    --data_path data/your_voice_data.csv \
    --audio_dir data/audio \
    --epochs 100 \
    --batch_size 16
```

See `backend/TRAINING_GUIDE.md` for detailed training instructions.

## 📚 API Documentation

Once the backend is running, visit:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Key Endpoints

#### Authentication
- `POST /api/v1/auth/login` - User login
- `POST /api/v1/auth/register` - User registration
- `POST /api/v1/auth/refresh` - Refresh access token

#### Patients
- `GET /api/v1/patients` - List patients (paginated)
- `POST /api/v1/patients` - Create patient
- `GET /api/v1/patients/{id}` - Get patient details
- `PUT /api/v1/patients/{id}` - Update patient
- `DELETE /api/v1/patients/{id}` - Delete patient

#### Text Analysis
- `POST /api/v1/analyses/text` - Analyze text for depression
- `GET /api/v1/analyses/text/{id}` - Get analysis results

#### Voice Analysis
- `POST /api/v1/analyses/voice` - Analyze voice recording
- `GET /api/v1/analyses/voice/{id}` - Get analysis results

## 🧪 Testing

### Backend Tests

```bash
cd backend
pytest
```

### Frontend Tests

```bash
cd frontend
npm test
```

### Model Tests

```bash
cd backend
python test_models.py
```

## 📁 Project Structure

```
depression-analysis-crm/
├── backend/
│   ├── app/
│   │   ├── api/          # API endpoints
│   │   ├── core/         # Core functionality (security, config)
│   │   ├── models/       # Database & ML models
│   │   ├── services/     # Business logic
│   │   └── main.py       # FastAPI application
│   ├── train_text_model.py
│   ├── train_voice_model.py
│   ├── quick_train.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/   # React components
│   │   ├── pages/        # Page components
│   │   ├── services/     # API services
│   │   ├── types/        # TypeScript types
│   │   └── App.tsx       # Main app component
│   └── package.json
├── .gitignore
└── README.md
```

## 🔒 Security Features

- **Field-level Encryption**: PHI data encrypted at rest
- **JWT Authentication**: Secure token-based auth
- **Password Hashing**: Argon2 algorithm
- **Audit Logging**: All PHI access logged
- **CORS Protection**: Configured for production
- **SQL Injection Prevention**: Parameterized queries
- **XSS Protection**: Input sanitization

## 🏥 HIPAA Compliance

- ✅ Access controls and user authentication
- ✅ Audit logging of PHI access
- ✅ Data encryption (at rest and in transit)
- ✅ Secure password policies
- ✅ Session management
- ✅ Data integrity checks

## 🛠️ Development

### Code Style

**Backend (Python)**:
- Follow PEP 8
- Use type hints
- Document with docstrings

**Frontend (TypeScript)**:
- Follow ESLint rules
- Use TypeScript strict mode
- Document complex logic

### Git Workflow

```bash
# Create feature branch
git checkout -b feature/your-feature-name

# Make changes and commit
git add .
git commit -m "feat: add your feature"

# Push to GitHub
git push origin feature/your-feature-name

# Create Pull Request on GitHub
```

## 📊 Model Performance

### Text Model
- **Accuracy**: 85-90% (severity classification)
- **MAE**: 5-10 points (depression score)
- **Inference Time**: ~10-20ms per sample (CPU)

### Voice Model
- **MAE**: 8-12 points (depression score)
- **Inference Time**: ~50-100ms per sample (CPU)

## 🤝 Contributing

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the LICENSE file for details.

## ⚠️ Disclaimer

This system is designed for research and educational purposes. It should not be used as the sole basis for clinical diagnosis or treatment decisions. Always consult with qualified mental health professionals for proper assessment and care.

## 📧 Contact

For questions or support, please open an issue on GitHub.

## 🙏 Acknowledgments

- FastAPI for the excellent web framework
- PyTorch for deep learning capabilities
- Material-UI for the beautiful UI components
- The open-source community for various tools and libraries

## 🗺️ Roadmap

- [ ] Multi-language support
- [ ] Mobile app (React Native)
- [ ] Advanced analytics dashboard
- [ ] Integration with EHR systems
- [ ] Real-time collaboration features
- [ ] Telemedicine integration
- [ ] Advanced ML models (Transformers, BERT)
- [ ] Federated learning for privacy-preserving training

---

**Built with ❤️ for mental health professionals**
