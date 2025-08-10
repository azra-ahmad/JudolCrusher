#!/bin/bash

# JudolCrusher Enhanced - Deployment Script
# Usage: ./deploy.sh [development|production]

set -e  # Exit on any error

ENV=${1:-development}
echo "🚀 Deploying JudolCrusher Enhanced in $ENV mode..."

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if required files exist
echo "📋 Checking required files..."
REQUIRED_FILES=(
    "credentials.json"
    "spam_model_svm_fresh.pkl"
    "dataset_final.csv"
    ".env"
)

for file in "${REQUIRED_FILES[@]}"; do
    if [ ! -f "$file" ]; then
        echo -e "${RED}❌ Missing required file: $file${NC}"
        exit 1
    fi
    echo -e "${GREEN}✅ Found: $file${NC}"
done

# Validate .env file
echo "🔧 Validating environment configuration..."
if [ ! -f ".env" ]; then
    echo -e "${YELLOW}⚠️  No .env file found. Copying from .env.example...${NC}"
    cp .env.example .env
    echo -e "${RED}❌ Please edit .env file with your actual values!${NC}"
    exit 1
fi

# Check required environment variables
source .env
REQUIRED_VARS=("SECRET_KEY" "GOOGLE_CREDENTIALS_FILE" "REDIRECT_URI")
for var in "${REQUIRED_VARS[@]}"; do
    if [ -z "${!var}" ]; then
        echo -e "${RED}❌ Missing environment variable: $var${NC}"
        exit 1
    fi
    echo -e "${GREEN}✅ Found: $var${NC}"
done

# Install/update dependencies
echo "📦 Installing dependencies..."
pip install -r requirements.txt

# Run security checks
echo "🛡️  Running security validation..."
python -c "
import os
from config import Config, DevelopmentConfig, ProductionConfig

# Validate config
config = ProductionConfig if os.environ.get('FLASK_ENV') == 'production' else DevelopmentConfig

# Check secret key strength
secret_key = config.SECRET_KEY
if isinstance(secret_key, str) and len(secret_key) < 32:
    print('❌ SECRET_KEY too short! Must be at least 32 characters')
    exit(1)

print('✅ Security validation passed')
"

# Database/corrections initialization
echo "🗃️  Initializing corrections dataset..."
python -c "
from app import initialize_corrections_csv
initialize_corrections_csv()
print('✅ Corrections dataset ready')
"

# Test model loading
echo "🤖 Testing model loading..."
python -c "
import pickle
import os
from preprocess import preprocess_text

try:
    model_path = os.environ.get('MODEL_PATH', 'spam_model_svm_fresh.pkl')
    with open(model_path, 'rb') as f:
        model = pickle.load(f)
    
    # Test prediction
    test_text = preprocess_text('test comment')
    prediction = model.predict([test_text])
    print(f'✅ Model loaded successfully. Test prediction: {prediction[0]}')
except Exception as e:
    print(f'❌ Model loading failed: {e}')
    exit(1)
"

if [ "$ENV" = "production" ]; then
    echo "🚀 Starting production deployment..."
    
    # Additional production checks
    if [ "$FLASK_ENV" != "production" ]; then
        echo -e "${RED}❌ FLASK_ENV must be 'production' for production deployment${NC}"
        exit 1
    fi
    
    if [[ "$REDIRECT_URI" != https://* ]]; then
        echo -e "${RED}❌ REDIRECT_URI must use HTTPS in production${NC}"
        exit 1
    fi
    
    # Build and start with Docker Compose
    echo "🐳 Building Docker containers..."
    docker-compose build --no-cache
    
    echo "🚀 Starting services..."
    docker-compose up -d
    
    # Wait for services to be ready
    echo "⏳ Waiting for services to start..."
    sleep 10
    
    # Health check
    echo "🏥 Running health checks..."
    if curl -f http://localhost:5000/health; then
        echo -e "${GREEN}✅ Deployment successful! Application is healthy.${NC}"
    else
        echo -e "${RED}❌ Health check failed!${NC}"
        docker-compose logs web
        exit 1
    fi
    
else
    echo "🧪 Starting development server..."
    
    export FLASK_ENV=development
    python app.py
fi

echo -e "${GREEN}🎉 JudolCrusher Enhanced deployed successfully in $ENV mode!${NC}"
