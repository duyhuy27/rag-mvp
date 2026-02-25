#!/bin/bash
# Test improvements after fixes
#
# Tests the 3 main issues that were fixed:
# 1. Issue 1: Deep implementation analysis
# 2. Issue 2: Multiple implementation recognition
# 3. Issue 3: Graph RAG + Adaptive Context + Multi-Agent logging

set -e

BASE_URL="http://localhost:8000"

echo "================================================================================"
echo "🧪 Testing improvements after fixes"
echo "================================================================================"
echo ""

# Check if server is running
if ! curl -s "${BASE_URL}/health" > /dev/null 2>&1; then
    echo "❌ Error: FastAPI server is not running at ${BASE_URL}"
    exit 1
fi

echo "✅ Server is running"
echo ""

# Test Case 1: Deep implementation analysis + Multiple implementations
echo "################################################################################"
echo "Test Case 1: Deep Implementation Analysis + Multiple Implementations"
echo "################################################################################"
echo ""
echo "Query: @camera-sdk Phân tích chi tiết luồng setWifi"
echo ""
echo "Expected improvements:"
echo "  ✓ Should extract parameter transformations (keepConnect ? 0 : 1)"
echo "  ✓ Should mention timeout mechanisms (awaitCommandSetTimeOut)"
echo "  ✓ Should mention error handling (validateValue)"
echo "  ✓ Should recognize 2 implementations: Tuya vs VNPT"
echo ""

echo "--- Testing /chat endpoint ---"
RESPONSE1=$(curl -s -X POST "${BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d '{
        "query": "@camera-sdk Phân tích chi tiết luồng setWifi, bao gồm parameter transformations, timeout mechanisms, error handling. Có bao nhiêu implementations?",
        "top_k": 10
    }')

echo "$RESPONSE1" | jq -r '.answer' | head -50
echo ""
echo "Reasoning trace:"
echo "$RESPONSE1" | jq -r '.reasoning_trace[]'
echo ""
echo "Graph context available: $(echo "$RESPONSE1" | jq -r 'if .graph_context then "Yes" else "No" end')"
echo ""

sleep 2

echo "--- Testing /chat/deep-search endpoint ---"
RESPONSE2=$(curl -s -X POST "${BASE_URL}/chat/deep-search" \
    -H "Content-Type: application/json" \
    -d '{
        "query": "@camera-sdk Phân tích chi tiết luồng setWifi, bao gồm parameter transformations, timeout mechanisms, error handling. Có bao nhiêu implementations?",
        "top_k": 10
    }')

echo "$RESPONSE2" | jq -r '.answer' | head -50
echo ""
echo "Reasoning trace:"
echo "$RESPONSE2" | jq -r '.reasoning_trace[]'
echo ""
echo "Graph context available: $(echo "$RESPONSE2" | jq -r 'if .graph_context then "Yes" else "No" end')"
echo ""

sleep 2

# Test Case 2: Graph RAG in deep-search
echo "################################################################################"
echo "Test Case 2: Graph RAG in Deep-Search"
echo "################################################################################"
echo ""
echo "Query: @camera-sdk Tìm tất cả methods liên quan đến wifi configuration"
echo ""
echo "Expected improvements:"
echo "  ✓ Deep-search should now include Graph RAG context"
echo "  ✓ Should show semantic signals from Neo4j"
echo "  ✓ Should show cross-platform traces"
echo ""

echo "--- Testing /chat/deep-search endpoint ---"
RESPONSE3=$(curl -s -X POST "${BASE_URL}/chat/deep-search" \
    -H "Content-Type: application/json" \
    -d '{
        "query": "@camera-sdk Tìm tất cả methods liên quan đến wifi configuration và bridge connections",
        "top_k": 10
    }')

echo "$RESPONSE3" | jq -r '.answer' | head -50
echo ""
echo "Reasoning trace:"
echo "$RESPONSE3" | jq -r '.reasoning_trace[]'
echo ""
if echo "$RESPONSE3" | jq -e '.graph_context' > /dev/null 2>&1; then
    echo "✅ Graph context included in deep-search!"
    echo "$RESPONSE3" | jq -r '.graph_context' | head -20
else
    echo "⚠️ No graph context in response"
fi
echo ""

echo "================================================================================"
echo "✅ All tests completed!"
echo "================================================================================"
echo ""
echo "Please review the answers above to verify:"
echo "1. ✓ Deep implementation details are extracted (not generic)"
echo "2. ✓ Multiple implementations are recognized and compared"
echo "3. ✓ Graph RAG is integrated in deep-search"
echo "4. ✓ Multi-agent reasoning traces are detailed"
echo ""
