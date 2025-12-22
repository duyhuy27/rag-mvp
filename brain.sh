#!/bin/bash
#
# Team Brain CLI Dashboard Launcher (Mac/Linux)
#
# Auto-starts Docker containers and launches the interactive dashboard.
# No manual docker-compose commands needed.

set -e

echo "🧠 Team Brain Command Center Launcher"
echo "======================================"
echo ""

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running."
    echo "   Please start Docker Desktop and try again."
    exit 1
fi

echo "✓ Docker is running"

# Start containers if not already running
echo ""
echo "🚀 Starting Team Brain containers..."
docker-compose up -d

# Wait for API health check
echo ""
echo "⏳ Waiting for API to be ready..."
MAX_ATTEMPTS=30
ATTEMPT=0

until curl -sf http://localhost:8000/health > /dev/null 2>&1; do
    ATTEMPT=$((ATTEMPT + 1))
    if [ $ATTEMPT -ge $MAX_ATTEMPTS ]; then
        echo "❌ API failed to start after $MAX_ATTEMPTS seconds"
        echo "   Check logs: docker-compose logs api"
        exit 1
    fi
    sleep 1
done

echo "✓ API is ready"
echo ""

# Launch dashboard inside container
echo "🧠 Launching Team Brain Dashboard..."
echo "======================================"
echo ""

docker exec -it team-brain-api python scripts/setup_brain.py

echo ""
echo "Dashboard session ended."
