# Quick Start Guide - Neo4j Graph RAG

## 🚀 Quick Start (5 minutes)

### 1. Start Services

```bash
docker-compose up -d neo4j api
```

Wait for services to be healthy (~30 seconds):
```bash
docker-compose logs -f neo4j
# Wait for: "Started."
```

### 2. Run Demo Script

```bash
./scripts/demo_graph_rag.sh
```

This will:
- ✅ Check service health
- ✅ Ingest test code into Neo4j
- ✅ Get cross-platform trace for `connectToWifi`
- ✅ Detect ghost bridges
- ✅ Display bridge statistics

### 3. Open Visualization

**Option A: Web UI (Recommended)**
```
http://localhost:8000/static/graph_visualization.html
```

**Option B: Neo4j Browser**
```
http://localhost:7474
Login: neo4j / memoria2026
```

---

## 📖 Manual Testing

### Test 1: Ingest Code

```bash
curl -X POST http://localhost:8000/api/v1/review/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "repo_path": "/app/tests/fixtures/bridge_test",
    "project_type": "flutter",
    "batch_size": 50
  }' | jq
```

### Test 2: Get Cross-Platform Trace

```bash
curl http://localhost:8000/api/v1/review/trace/connectToWifi | jq
```

### Test 3: Detect Ghost Bridges

```bash
curl http://localhost:8000/api/v1/review/ghost-bridges | jq
```

### Test 4: Run Multi-Agent Review

```bash
curl -X POST http://localhost:8000/api/v1/review/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "jira_description": "Fix WiFi connection timeout",
    "mr_diff": "diff --git a/lib/wifi_manager.dart..."
  }' | jq .report
```

---

## 🧪 Run Tests

```bash
# All tests
pytest tests/unit/test_neo4j/ -v

# Specific tests
pytest tests/unit/test_neo4j/test_code_parser.py -v
pytest tests/unit/test_neo4j/test_driver.py -v
pytest tests/unit/test_neo4j/test_cypher_queries.py -v

# With coverage
pytest tests/unit/test_neo4j/ --cov=app --cov-report=html
```

---

## 📊 Access Points

| Service | URL | Credentials |
|---------|-----|-------------|
| API Docs | http://localhost:8000/docs | - |
| Visualization | http://localhost:8000/static/graph_visualization.html | - |
| Neo4j Browser | http://localhost:7474 | neo4j / memoria2026 |
| Health Check | http://localhost:8000/health | - |

---

## 🎯 Key Features Implemented

✅ **Tree-sitter AST Parsing** - 100% accurate code parsing  
✅ **Neo4j Graph Database** - Cross-platform relationship tracking  
✅ **Multi-Agent Workflow** - LangGraph orchestration  
✅ **Reasoning Trace** - AI transparency for stakeholder trust  
✅ **Ghost Bridge Detection** - Find unhandled bridge calls  
✅ **Visual Graph UI** - Beautiful Cytoscape.js visualization  
✅ **Composite Deduplication** - Proper channel + method uniqueness  

---

## 🐛 Troubleshooting

### Neo4j won't start
```bash
# Check logs
docker-compose logs neo4j

# Restart service
docker-compose restart neo4j
```

### Tree-sitter compilation error
```bash
# Rebuild with build tools
docker-compose build --no-cache api
```

### No trace found
```bash
# Verify ingestion
curl http://localhost:8000/api/v1/review/statistics | jq

# Re-ingest
curl -X POST http://localhost:8000/api/v1/review/ingest \
  -H "Content-Type: application/json" \
  -d '{"repo_path": "/app/tests/fixtures/bridge_test", "project_type": "flutter"}'
```

---

## 📚 Next Steps

1. Read full implementation guide: `docs/NEO4J_GRAPH_RAG_IMPLEMENTATION.md`
2. Explore API endpoints: http://localhost:8000/docs
3. Run Cypher queries in Neo4j Browser
4. Customize visualization colors/layout in `app/static/graph_visualization.html`

---

**Status**: ✅ Ready to demo!
