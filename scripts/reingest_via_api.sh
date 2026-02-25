#!/bin/bash
# Re-ingest camera repos via API endpoints
#
# This script calls the /ingest/local endpoint to re-ingest the 3 camera repos
# with full AST metadata support.

set -e

BASE_URL="http://localhost:8000"

echo "================================================================================"
echo "🚀 Re-ingesting 3 camera repos with AST metadata via API"
echo "================================================================================"
echo ""

# Check if server is running
if ! curl -s "${BASE_URL}/health" > /dev/null 2>&1; then
    echo "❌ Error: FastAPI server is not running at ${BASE_URL}"
    echo "Please start the server first:"
    echo "  docker-compose up -d"
    echo "  OR"
    echo "  source .venv/bin/activate && uvicorn app.main:app --reload"
    exit 1
fi

echo "✅ Server is running"
echo ""

# Repos to ingest
declare -a REPOS=(
    '{"local_path":"/Users/huangan/VNPTSpace/new/oh-camerasdk-flutter","repo_name":"oh-camerasdk-flutter","branch":"main","project_tag":"camera-sdk","force_reingest":true}'
    '{"local_path":"/Users/huangan/VNPTSpace/new/OHCameraSDK-Android","repo_name":"OHCameraSDK-Android","branch":"main","project_tag":"camera-sdk","force_reingest":true}'
    '{"local_path":"/Users/huangan/VNPTSpace/new/camera-module-flutter","repo_name":"camera-module-flutter","branch":"main","project_tag":"camera-sdk","force_reingest":true}'
)

TOTAL_CHUNKS=0

# Ingest each repo
for i in "${!REPOS[@]}"; do
    REPO_JSON="${REPOS[$i]}"
    REPO_NAME=$(echo "$REPO_JSON" | jq -r '.repo_name')
    
    echo "--------------------------------------------------------------------------------"
    echo "[$(($i + 1))/3] Ingesting: $REPO_NAME"
    echo "--------------------------------------------------------------------------------"
    
    RESPONSE=$(curl -s -X POST "${BASE_URL}/ingest/local" \
        -H "Content-Type: application/json" \
        -d "$REPO_JSON")
    
    # Check if ingestion was successful
    if echo "$RESPONSE" | jq -e '.chunks_added' > /dev/null 2>&1; then
        CHUNKS=$(echo "$RESPONSE" | jq -r '.chunks_added')
        FILES=$(echo "$RESPONSE" | jq -r '.files_processed')
        COMMIT=$(echo "$RESPONSE" | jq -r '.commit_hash' | cut -c1-8)
        
        echo "✅ Success: $CHUNKS chunks, $FILES files"
        echo "   Commit: $COMMIT"
        TOTAL_CHUNKS=$((TOTAL_CHUNKS + CHUNKS))
    else
        echo "❌ Failed: $RESPONSE"
    fi
    echo ""
done

echo "================================================================================"
echo "✅ Re-ingestion completed!"
echo "📊 Total chunks indexed: $TOTAL_CHUNKS"
echo "================================================================================"
echo ""
echo "🔍 AST Metadata included:"
echo "  - function_name: Name of the function/method"
echo "  - line_start: Starting line number"
echo "  - line_end: Ending line number"
echo "  - chunk_type: Type (method, class, function, paragraph)"
echo "  - ast_node_type: Tree-sitter node type"
echo ""
echo "🎯 Next step: Run test script"
echo "  ./scripts/test_improvements.sh"
echo ""
