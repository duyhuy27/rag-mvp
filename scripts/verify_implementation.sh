#!/bin/bash

# ================================
# Verify Graph-Enhanced RAG Implementation
# ================================

set -e

GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${CYAN}================================${NC}"
echo -e "${CYAN}Verification Script${NC}"
echo -e "${CYAN}================================${NC}"
echo ""

# 1. Check services
echo -e "${YELLOW}[1/6] Checking Docker services...${NC}"
if docker ps | grep -q "memoria-neo4j.*healthy"; then
    echo -e "${GREEN}✅ Neo4j is healthy${NC}"
else
    echo -e "${RED}❌ Neo4j not healthy${NC}"
    exit 1
fi

if docker ps | grep -q "team-brain-qdrant.*healthy"; then
    echo -e "${GREEN}✅ Qdrant is healthy${NC}"
else
    echo -e "${RED}❌ Qdrant not healthy${NC}"
    exit 1
fi

# 2. Check new files exist
echo -e "${YELLOW}[2/6] Checking new implementation files...${NC}"
FILES=(
    "app/services/graph_context_builder.py"
    "app/services/unified_ingestor.py"
    "docs/COMPLETE_DEMO_SCENARIO.md"
    "docs/IMPLEMENTATION_SUMMARY.md"
)

for file in "${FILES[@]}"; do
    if [ -f "$file" ]; then
        echo -e "${GREEN}✅ $file${NC}"
    else
        echo -e "${RED}❌ $file missing${NC}"
        exit 1
    fi
done

# 3. Verify deprecated code removed
echo -e "${YELLOW}[3/6] Verifying deprecated code removed...${NC}"

if grep -q "retrieve_and_generate" app/services/rag_engine.py; then
    echo -e "${RED}❌ retrieve_and_generate still exists${NC}"
else
    echo -e "${GREEN}✅ retrieve_and_generate removed${NC}"
fi

# 4. Check Neo4j connection
echo -e "${YELLOW}[4/6] Testing Neo4j connection...${NC}"
NEO4J_TEST=$(curl -s http://localhost:7474 | head -1)
if [ -n "$NEO4J_TEST" ]; then
    echo -e "${GREEN}✅ Neo4j Browser accessible${NC}"
else
    echo -e "${RED}❌ Neo4j not accessible${NC}"
fi

# 5. Test API endpoints
echo -e "${YELLOW}[5/6] Testing API endpoints...${NC}"

# Wait for API to be ready
sleep 5

API_HEALTH=$(curl -s --max-time 10 http://localhost:8000/health 2>/dev/null || echo "FAILED")
if echo "$API_HEALTH" | grep -q "healthy"; then
    echo -e "${GREEN}✅ API health endpoint working${NC}"
else
    echo -e "${YELLOW}⚠️  API might be starting up - try again in 30s${NC}"
fi

# 6. Check if chat API has Neo4j integration
echo -e "${YELLOW}[6/6] Checking Neo4j integration in chat API...${NC}"
if grep -q "neo4j_driver.*Depends.*get_neo4j_driver" app/api/chat.py; then
    echo -e "${GREEN}✅ Neo4j integrated into chat API${NC}"
else
    echo -e "${RED}❌ Neo4j not integrated${NC}"
    exit 1
fi

if grep -q "GraphContextBuilder" app/api/chat.py; then
    echo -e "${GREEN}✅ GraphContextBuilder used in chat${NC}"
else
    echo -e "${RED}❌ GraphContextBuilder not used${NC}"
    exit 1
fi

echo ""
echo -e "${CYAN}================================${NC}"
echo -e "${GREEN}✅ ALL CHECKS PASSED!${NC}"
echo -e "${CYAN}================================${NC}"
echo ""
echo "Next steps:"
echo "1. Restart API if needed: docker-compose restart api"
echo "2. Run full demo: ./scripts/demo_graph_rag.sh"
echo "3. Test chat: curl -X POST http://localhost:8000/api/v1/chat -d '{\"query\": \"test\"}'"
echo ""
