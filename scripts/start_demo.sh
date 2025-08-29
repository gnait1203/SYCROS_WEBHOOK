#!/bin/bash
# Demo startup script for SYCROS Grafana Webhook Adapter

set -e

echo "=== SYCROS Grafana Webhook Adapter Demo ==="

# Check if uv is available
if command -v uv >/dev/null 2>&1; then
    echo "Using uv for dependency management..."
    UV_AVAILABLE=true
else
    echo "uv not found, using pip..."
    UV_AVAILABLE=false
fi

# Install dependencies if needed
if [ ! -d ".venv" ] && [ "$UV_AVAILABLE" = true ]; then
    echo "Installing dependencies with uv..."
    uv sync
elif [ ! -d "venv" ] && [ "$UV_AVAILABLE" = false ]; then
    echo "Creating virtual environment and installing dependencies..."
    python -m venv venv
    source venv/bin/activate
    pip install -e .
fi

# Create demo environment file if it doesn't exist
if [ ! -f ".env" ]; then
    echo "Creating demo .env file..."
    cp config.env.template .env
    echo "✅ Created .env file from template"
    echo "📝 You can edit .env to customize settings"
fi

# Make scripts executable
chmod +x scripts/*.sh 2>/dev/null || true

echo ""
echo "🚀 Starting SYCROS Webhook Adapter in demo mode..."
echo "📍 Server will be available at: http://localhost:8080"
echo ""
echo "Available endpoints:"
echo "  • POST /webhook/grafana  - Main webhook endpoint"
echo "  • GET  /healthz          - Health check"
echo "  • GET  /ready            - Readiness check"
echo "  • GET  /metrics          - Metrics and statistics"
echo "  • GET  /docs             - API documentation (debug mode)"
echo ""
echo "Press Ctrl+C to stop the server"
echo "========================="

# Set demo environment
export LOG_LEVEL=DEBUG
export PORT=8080

# Start the application
if [ "$UV_AVAILABLE" = true ]; then
    uv run python main.py
else
    source venv/bin/activate
    python main.py
fi 