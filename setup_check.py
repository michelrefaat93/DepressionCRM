#!/usr/bin/env python3
"""
Setup verification script for Depression Analysis CRM.

This script checks if all required dependencies and configurations
are properly set up for development.
"""

import sys
import subprocess
import os
from pathlib import Path

def check_python_version():
    """Check if Python version is 3.11 or higher."""
    version = sys.version_info
    if version.major == 3 and version.minor >= 11:
        print(f"✅ Python {version.major}.{version.minor}.{version.micro} - OK")
        return True
    else:
        print(f"❌ Python {version.major}.{version.minor}.{version.micro} - Need Python 3.11+")
        return False

def check_docker():
    """Check if Docker is installed and running."""
    try:
        result = subprocess.run(['docker', '--version'], capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ Docker - {result.stdout.strip()}")
            
            # Check if Docker daemon is running
            result = subprocess.run(['docker', 'ps'], capture_output=True, text=True)
            if result.returncode == 0:
                print("✅ Docker daemon - Running")
                return True
            else:
                print("❌ Docker daemon - Not running")
                return False
        else:
            print("❌ Docker - Not installed")
            return False
    except FileNotFoundError:
        print("❌ Docker - Not found in PATH")
        return False

def check_docker_compose():
    """Check if Docker Compose is installed."""
    try:
        result = subprocess.run(['docker-compose', '--version'], capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ Docker Compose - {result.stdout.strip()}")
            return True
        else:
            print("❌ Docker Compose - Not installed")
            return False
    except FileNotFoundError:
        print("❌ Docker Compose - Not found in PATH")
        return False

def check_node():
    """Check if Node.js is installed."""
    try:
        result = subprocess.run(['node', '--version'], capture_output=True, text=True)
        if result.returncode == 0:
            version = result.stdout.strip()
            print(f"✅ Node.js - {version}")
            return True
        else:
            print("❌ Node.js - Not installed")
            return False
    except FileNotFoundError:
        print("❌ Node.js - Not found in PATH")
        return False

def check_npm():
    """Check if npm is installed."""
    try:
        result = subprocess.run(['npm', '--version'], capture_output=True, text=True)
        if result.returncode == 0:
            version = result.stdout.strip()
            print(f"✅ npm - v{version}")
            return True
        else:
            print("❌ npm - Not installed")
            return False
    except FileNotFoundError:
        print("❌ npm - Not found in PATH")
        return False

def check_project_structure():
    """Check if project structure is correct."""
    required_files = [
        'backend/requirements.txt',
        'backend/app/main.py',
        'frontend/package.json',
        'docker-compose.yml',
        '.env.example'
    ]
    
    all_exist = True
    for file_path in required_files:
        if Path(file_path).exists():
            print(f"✅ {file_path} - Exists")
        else:
            print(f"❌ {file_path} - Missing")
            all_exist = False
    
    return all_exist

def check_env_file():
    """Check if .env file exists."""
    if Path('.env').exists():
        print("✅ .env file - Exists")
        return True
    else:
        print("⚠️  .env file - Missing (copy from .env.example)")
        return False

def main():
    """Run all setup checks."""
    print("🔍 Depression Analysis CRM - Setup Verification")
    print("=" * 50)
    
    checks = [
        ("Python Version", check_python_version),
        ("Docker", check_docker),
        ("Docker Compose", check_docker_compose),
        ("Node.js", check_node),
        ("npm", check_npm),
        ("Project Structure", check_project_structure),
        ("Environment File", check_env_file),
    ]
    
    passed = 0
    total = len(checks)
    
    for name, check_func in checks:
        print(f"\n📋 Checking {name}:")
        if check_func():
            passed += 1
    
    print("\n" + "=" * 50)
    print(f"📊 Setup Check Results: {passed}/{total} passed")
    
    if passed == total:
        print("🎉 All checks passed! You're ready to start development.")
        print("\nNext steps:")
        print("1. Copy .env.example to .env and update the values")
        print("2. Run 'make setup' to install dependencies")
        print("3. Run 'make start' to start the development environment")
        return 0
    else:
        print("❌ Some checks failed. Please fix the issues above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())