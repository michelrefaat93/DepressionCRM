"""
Setup checker for Depression Analysis CRM.

Checks if all prerequisites are installed and configured.
"""

import sys
import subprocess
import os
from pathlib import Path


def check_command(command, name):
    """Check if a command is available."""
    try:
        result = subprocess.run(
            [command, "--version"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            version = result.stdout.split('\n')[0]
            print(f"✓ {name}: {version}")
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    
    print(f"✗ {name}: Not found")
    return False


def check_python_packages():
    """Check if required Python packages are installed."""
    try:
        import fastapi
        import sqlalchemy
        import torch
        print(f"✓ Python packages: FastAPI, SQLAlchemy, PyTorch installed")
        return True
    except ImportError as e:
        print(f"✗ Python packages: Missing {e.name}")
        return False


def check_node_packages():
    """Check if Node.js packages are installed."""
    frontend_path = Path("frontend/node_modules")
    if frontend_path.exists():
        print(f"✓ Node packages: Installed in frontend/node_modules")
        return True
    else:
        print(f"✗ Node packages: Run 'npm install' in frontend directory")
        return False


def check_postgresql():
    """Check if PostgreSQL is accessible."""
    try:
        # Try to connect using psql
        result = subprocess.run(
            ["psql", "--version"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            print(f"✓ PostgreSQL client: {result.stdout.strip()}")
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    
    # Check if Docker is available
    try:
        result = subprocess.run(
            ["docker", "ps"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            print(f"✓ Docker: Available (can use docker-compose for PostgreSQL)")
            return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    
    print(f"✗ PostgreSQL: Not found (install PostgreSQL or Docker)")
    return False


def check_env_files():
    """Check if .env files exist."""
    backend_env = Path("backend/.env")
    frontend_env = Path("frontend/.env")
    
    backend_ok = backend_env.exists()
    frontend_ok = frontend_env.exists()
    
    if backend_ok:
        print(f"✓ Backend .env: Found")
    else:
        print(f"✗ Backend .env: Not found (copy from .env.example)")
    
    if frontend_ok:
        print(f"✓ Frontend .env: Found")
    else:
        print(f"✗ Frontend .env: Not found (copy from .env.example)")
    
    return backend_ok and frontend_ok


def check_database_connection():
    """Check if database connection works."""
    try:
        # Add backend to path
        sys.path.insert(0, str(Path("backend").absolute()))
        
        from app.core.database import engine
        from sqlalchemy import text
        
        with engine.connect() as conn:
            result = conn.execute(text("SELECT version();"))
            version = result.fetchone()[0]
            print(f"✓ Database connection: Connected to PostgreSQL")
            print(f"  Version: {version[:50]}...")
            return True
    except Exception as e:
        print(f"✗ Database connection: Failed - {str(e)[:100]}")
        return False


def main():
    """Run all checks."""
    print("=" * 70)
    print("Depression Analysis CRM - Setup Checker")
    print("=" * 70)
    print()
    
    checks = []
    
    print("Checking prerequisites...")
    print("-" * 70)
    checks.append(check_command("python", "Python"))
    checks.append(check_command("node", "Node.js"))
    checks.append(check_command("npm", "npm"))
    checks.append(check_postgresql())
    print()
    
    print("Checking Python environment...")
    print("-" * 70)
    checks.append(check_python_packages())
    print()
    
    print("Checking Node.js environment...")
    print("-" * 70)
    checks.append(check_node_packages())
    print()
    
    print("Checking configuration...")
    print("-" * 70)
    checks.append(check_env_files())
    print()
    
    print("Checking database connection...")
    print("-" * 70)
    checks.append(check_database_connection())
    print()
    
    print("=" * 70)
    passed = sum(checks)
    total = len(checks)
    
    if passed == total:
        print(f"✓ All checks passed ({passed}/{total})")
        print()
        print("You're ready to start the application!")
        print()
        print("Next steps:")
        print("1. Start backend: cd backend && python -m uvicorn app.main:app --reload")
        print("2. Start frontend: cd frontend && npm start")
        print("3. Open browser: http://localhost:3000")
    else:
        print(f"✗ Some checks failed ({passed}/{total} passed)")
        print()
        print("Please fix the issues above before starting the application.")
        print()
        print("For help:")
        print("- PostgreSQL setup: See POSTGRESQL_SETUP.md")
        print("- Application start: See START_APPLICATION.md")
        print("- Deployment: See DEPLOYMENT.md")
    
    print("=" * 70)
    
    return passed == total


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
