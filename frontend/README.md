# Depression Analysis CRM - Frontend

React/TypeScript frontend for the Clinical Depression Analysis CRM system.

## Features

- **Authentication**: Secure login/register with JWT tokens
- **Patient Management**: CRUD operations for patient records
- **Text Analysis**: Depression analysis from text input
- **Voice Analysis**: Depression analysis from voice recordings
- **Reports**: Generate PDF/CSV reports
- **Dashboard**: Overview of system statistics
- **Responsive Design**: Works on desktop and tablet devices

## Tech Stack

- **React 18** - UI library
- **TypeScript** - Type safety
- **Material-UI (MUI)** - Component library
- **React Router** - Routing
- **Axios** - HTTP client
- **React Hot Toast** - Notifications
- **Recharts** - Data visualization

## Getting Started

### Prerequisites

- Node.js 18+ and npm

### Installation

```bash
# Install dependencies
npm install

# Copy environment variables
cp .env.example .env

# Update .env with your API URL
```

### Development

```bash
# Start development server
npm start

# Runs on http://localhost:3000
```

### Build

```bash
# Create production build
npm run build

# Output in /build directory
```

### Testing

```bash
# Run tests
npm test

# Run tests with coverage
npm test -- --coverage
```

### Linting

```bash
# Run ESLint
npm run lint

# Fix linting issues
npm run lint:fix

# Format code with Prettier
npm run format
```

## Project Structure

```
src/
├── components/       # Reusable components
│   └── Layout/      # Layout components
├── contexts/        # React contexts (Auth, etc.)
├── hooks/           # Custom React hooks
├── pages/           # Page components
├── routes/          # Routing configuration
├── services/        # API services
├── theme/           # MUI theme configuration
├── types/           # TypeScript type definitions
├── utils/           # Utility functions
├── App.tsx          # Main app component
└── index.tsx        # Entry point
```

## Available Routes

- `/login` - Login page
- `/register` - Registration page
- `/dashboard` - Main dashboard (protected)
- `/patients` - Patient list (protected)
- `/patients/:id` - Patient details (protected)
- `/text-analysis` - Text analysis interface (protected)
- `/voice-analysis` - Voice analysis interface (protected)
- `/reports` - Reports page (protected)
- `/profile` - User profile (protected)

## Environment Variables

- `REACT_APP_API_URL` - Backend API URL (default: http://localhost:8000/api/v1)
- `REACT_APP_ENVIRONMENT` - Environment (development/production)

## Docker

```bash
# Build Docker image
docker build -t depression-crm-frontend .

# Run container
docker run -p 80:80 depression-crm-frontend
```

## Contributing

1. Follow TypeScript best practices
2. Use functional components with hooks
3. Maintain responsive design
4. Write tests for new features
5. Follow the existing code style

## License

Proprietary - Clinical Research Use Only
