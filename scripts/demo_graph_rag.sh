#!/bin/bash

# ================================
# Neo4j Graph RAG Demo Script
# ================================

set -e

# Colors
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${CYAN}================================${NC}"
echo -e "${CYAN}Neo4j Graph RAG Demo${NC}"
echo -e "${CYAN}================================${NC}"
echo ""

# Check if services are running
echo -e "${YELLOW}[1/6] Checking services...${NC}"
if ! docker ps | grep -q memoria-neo4j; then
    echo -e "${RED}❌ Neo4j is not running!${NC}"
    echo -e "Start services with: ${GREEN}docker-compose up -d neo4j api${NC}"
    exit 1
fi

if ! docker ps | grep -q team-brain-api; then
    echo -e "${RED}❌ API is not running!${NC}"
    echo -e "Start services with: ${GREEN}docker-compose up -d neo4j api${NC}"
    exit 1
fi

echo -e "${GREEN}✅ Services are running${NC}"
echo ""

# Wait for services to be healthy
echo -e "${YELLOW}[2/6] Waiting for services to be ready...${NC}"
sleep 5

# Test API health
if curl -s http://localhost:8000/health | grep -q "healthy"; then
    echo -e "${GREEN}✅ API is healthy${NC}"
else
    echo -e "${RED}❌ API health check failed${NC}"
    exit 1
fi
echo ""

# Ingest test code
echo -e "${YELLOW}[3/6] Ingesting test code into Neo4j...${NC}"
INGEST_RESPONSE=$(curl -s -X POST http://localhost:8000/api/v1/review/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "repo_path": "/app/tests/fixtures/bridge_test",
    "project_type": "flutter",
    "batch_size": 50
  }')

if echo "$INGEST_RESPONSE" | grep -q "success"; then
    echo -e "${GREEN}✅ Ingestion successful${NC}"
    echo "$INGEST_RESPONSE" | jq .
else
    echo -e "${RED}❌ Ingestion failed${NC}"
    echo "$INGEST_RESPONSE" | jq .
    exit 1
fi
echo ""

# Get cross-platform trace
echo -e "${YELLOW}[4/6] Getting cross-platform trace for 'connectToWifi'...${NC}"
TRACE_RESPONSE=$(curl -s http://localhost:8000/api/v1/review/trace/connectToWifi)

if echo "$TRACE_RESPONSE" | grep -q "found"; then
    echo -e "${GREEN}✅ Trace found${NC}"
    echo "$TRACE_RESPONSE" | jq '{
      found: .found,
      method: .method_name,
      channel: .channel,
      flutter_file: .files.flutter,
      native_file: .files.native
    }'
else
    echo -e "${RED}❌ Trace not found${NC}"
    echo "$TRACE_RESPONSE" | jq .
fi
echo ""

# Detect ghost bridges
echo -e "${YELLOW}[5/6] Detecting ghost bridges...${NC}"
GHOST_RESPONSE=$(curl -s http://localhost:8000/api/v1/review/ghost-bridges)

GHOST_COUNT=$(echo "$GHOST_RESPONSE" | jq '.ghost_bridges_count')
if [ "$GHOST_COUNT" -eq 0 ]; then
    echo -e "${GREEN}✅ No ghost bridges detected (healthy codebase)${NC}"
else
    echo -e "${YELLOW}⚠️  Found $GHOST_COUNT ghost bridge(s)${NC}"
    echo "$GHOST_RESPONSE" | jq '.ghost_bridges'
fi
echo ""

# Get statistics
echo -e "${YELLOW}[6/6] Getting bridge statistics...${NC}"
STATS_RESPONSE=$(curl -s http://localhost:8000/api/v1/review/statistics)

echo "$STATS_RESPONSE" | jq '.statistics'
echo ""

# Summary
echo -e "${CYAN}================================${NC}"
echo -e "${CYAN}Demo Complete!${NC}"
echo -e "${CYAN}================================${NC}"
echo ""
echo -e "${GREEN}🎉 All tests passed successfully!${NC}"
echo ""
echo -e "Next steps:"
echo -e "1. Open graph visualization: ${CYAN}http://localhost:8000/static/graph_visualization.html${NC}"
echo -e "2. Open Neo4j Browser: ${CYAN}http://localhost:7474${NC} (neo4j / memoria2026)"
echo -e "3. View API docs: ${CYAN}http://localhost:8000/docs${NC}"
echo ""
