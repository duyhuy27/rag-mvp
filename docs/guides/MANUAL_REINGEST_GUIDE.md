# 📘 Manual Re-Ingestion Guide

## Mục đích
Re-ingest 3 camera repos để populate đầy đủ AST metadata vào vector store.

---

## Bước 1: Đảm bảo services đang chạy

```bash
cd /Users/huangan/SpaceX/rag/memoria-rag-mvp_001

# Check services
docker-compose ps

# Nếu chưa chạy
docker-compose up -d

# Check logs
docker-compose logs -f memoria_api
```

---

## Bước 2: Vào container và re-ingest

### Option A: Sử dụng ingest_local_direct.py script

```bash
# Vào container
docker-compose exec memoria_api bash

# Hoặc từ host với venv
source .venv/bin/activate

# Run script (đã có sẵn trong project)
python scripts/ingest_local_direct.py
```

### Option B: Sử dụng Python interactive

```bash
# Vào container
docker-compose exec memoria_api python

# Trong Python shell:
import asyncio
from pathlib import Path
from app.core.config import get_settings
from app.services.git_ingestor import GitIngestor
from app.services.embedding_service import init_embedding_service
from app.services.vector_store import init_vector_service

async def reingest():
    settings = get_settings()
    
    # Initialize services
    embedding_service = await init_embedding_service(settings)
    vector_service = await init_vector_service(settings)
    
    # Create ingestor
    ingestor = GitIngestor(
        embedding_service=embedding_service,
        vector_service=vector_service,
        settings=settings,
    )
    
    repos = [
        {
            "path": "/Users/huangan/VNPTSpace/new/oh-camerasdk-flutter",
            "name": "oh-camerasdk-flutter",
            "project_tag": "camera-sdk",
            "branch": "main",
        },
        {
            "path": "/Users/huangan/VNPTSpace/new/OHCameraSDK-Android",
            "name": "OHCameraSDK-Android",
            "project_tag": "camera-sdk",
            "branch": "main",
        },
        {
            "path": "/Users/huangan/VNPTSpace/new/camera-module-flutter",
            "name": "camera-module-flutter",
            "project_tag": "camera-sdk",
            "branch": "main",
        },
    ]
    
    for repo in repos:
        print(f"\\nIngesting: {repo['name']}")
        result = await ingestor.ingest_local_directory(
            local_path=repo["path"],
            repo_name=repo["name"],
            branch=repo["branch"],
            project_tag=repo["project_tag"],
            force_reingest=True,
        )
        print(f"✅ Done: {result.get('chunks_added', 0)} chunks")

# Run
asyncio.run(reingest())
```

---

## Bước 3: Verify AST metadata

```bash
# Test query to check AST metadata
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "query": "@camera-sdk Show me the setWifi method implementation",
    "top_k": 5
  }' | jq '.sources[0].metadata'
```

**Expected metadata:**
```json
{
  "function_name": "setWifi",
  "line_start": 123,
  "line_end": 145,
  "chunk_type": "method",
  "ast_node_type": "method_declaration"
}
```

---

## Bước 4: Test các improvements

### Test 1: Deep Implementation Analysis

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "query": "@camera-sdk Phân tích chi tiết setWifi implementation, bao gồm parameter transformations, timeout, error handling",
    "top_k": 10
  }'
```

**Verify:**
- ✅ Response mentions parameter transformations (keepConnect → 0/1)
- ✅ Response mentions timeout (awaitCommandSetTimeOut)
- ✅ Response mentions error handling (validateValue)
- ✅ Response is NOT generic ("gọi API")

### Test 2: Multiple Implementations

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "query": "@camera-sdk Có bao nhiêu camera implementations? So sánh chúng",
    "top_k": 10
  }'
```

**Verify:**
- ✅ Response mentions "2 implementations"
- ✅ Response lists Tuya Camera (OHTuyaCameraDevice.kt)
- ✅ Response lists VNPT Camera (OHVNPTCameraDevice.kt)
- ✅ Response compares the differences

### Test 3: Graph RAG in Deep-Search

```bash
curl -X POST http://localhost:8000/chat/deep-search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "@camera-sdk Tìm tất cả methods liên quan wifi configuration",
    "top_k": 10
  }'
```

**Verify:**
- ✅ Response includes "graph_context" field
- ✅ Reasoning trace mentions "Graph RAG: Yes (X signals, Y traces)"
- ✅ Response includes semantic signals
- ✅ Response includes cross-platform traces

### Test 4: Multi-Agent Reasoning Trace

```bash
curl -X POST http://localhost:8000/chat/deep-search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "@camera-sdk How does wifi configuration work?",
    "top_k": 10
  }' | jq '.reasoning_trace'
```

**Verify:**
- ✅ Reasoning trace includes "[Query Analyzer] ..."
- ✅ Reasoning trace includes "[Initial Retrieval] ..."
- ✅ Reasoning trace includes "[Entity Extractor] ..."
- ✅ Reasoning trace includes "[Expansion Search] ..."
- ✅ Reasoning trace includes "[Synthesizer] ..."

---

## Troubleshooting

### Issue: "EmbeddingService not initialized"
**Solution:** Services need to be initialized as part of app startup. Use docker-compose or run within app context.

### Issue: "File not found"
**Solution:** 
1. Check repo paths are correct
2. Mount volumes in docker-compose.yml:
```yaml
volumes:
  - /Users/huangan/VNPTSpace/new:/mnt/repos:ro
```

### Issue: "No AST metadata in chunks"
**Solution:**
1. Verify AST chunker is enabled in git_ingestor
2. Check file extensions are supported (.dart, .kt, .java, .py, etc.)
3. Re-run with `force_reingest=True`

---

## Expected Results

### Trước khi fix:
- Generic responses: "Gọi API để setWifi"
- Không nhận biết multiple implementations
- Deep-search không có Graph RAG
- Reasoning trace không chi tiết

### Sau khi fix + re-ingest:
- ✅ Detailed analysis: "keepConnect ? 0 : 1, timeout 30s, validateValue check"
- ✅ Nhận biết: "2 implementations: Tuya vs VNPT, khác biệt..."
- ✅ Deep-search có Graph RAG với signals và traces
- ✅ Reasoning trace chi tiết từng agent node

---

## Contact

Nếu có vấn đề, check:
1. `FIXES_SUMMARY.md` - Tổng hợp tất cả fixes
2. `docker-compose logs` - Service logs
3. Qdrant UI: http://localhost:6333/dashboard

Good luck! 🚀
