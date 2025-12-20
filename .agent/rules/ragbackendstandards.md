---
trigger: always_on
---

---
description: RAG Backend Development Standards - Memoria RAG MVP
---

# 🧠 RAG Backend Development Standards

## 1. Project Architecture (Clean Code)

### 1.1. API Layer (`app/api/`)
**Nhiệm vụ duy nhất:** Nhận Request → Validate → Gọi Service → Trả Response.

```python
# ✅ DO: Thin controller, delegate to service
@router.post("/chat")
async def chat(
    request: ChatRequest,
    rag_engine: RAGEngineDep,
    vector_service: VectorServiceDep,
) -> ChatResponse:
    # Validate via Pydantic (automatic)
    # Call services
    result = await rag_engine.generate_answer(...)
    return ChatResponse(...)

# ❌ DON'T: Business logic in API layer
@router.post("/chat")
async def chat(request: ChatRequest) -> ChatResponse:
    # NEVER do chunking, embedding, or DB operations here
    chunks = text.split("\n\n")  # ❌ Logic belongs in Service
    embeddings = model.encode(chunks)  # ❌ Logic belongs in Service
```

**Files hiện có:**
- `chat.py` - Chat endpoint (RAG pipeline)
- `ingest.py` - Document & Git ingestion endpoints
- `deps.py` - FastAPI Dependencies (DI)

---

### 1.2. Service Layer (`app/services/`)
**Nhiệm vụ:** Chứa toàn bộ business logic. Mọi tương tác với external services (Qdrant, OpenAI, Git) **BẮT BUỘC** nằm ở đây.

| Service | Responsibility |
|---------|----------------|
| `git_ingestor.py` | Clone repo, chunking, file filtering |
| `vector_store.py` | Qdrant CRUD, hybrid search |
| `embedding_service.py` | Dense + Sparse embedding generation |
| `rag_engine.py` | LLM interaction, prompt management |

```python
# ✅ DO: Encapsulate external calls in service
class VectorService:
    async def add_documents(self, documents, dense_vectors, sparse_vectors):
        # All Qdrant logic here
        await self.client.upsert(...)

# ❌ DON'T: Direct Qdrant calls in API layer
```

---

### 1.3. Core Layer (`app/core/`)
**Nhiệm vụ:** Infrastructure concerns only.

| File | Purpose |
|------|---------|
| `config.py` | Pydantic Settings, environment variables |
| `exceptions.py` | Custom exceptions, global error handlers |

**Exception Hierarchy:**
```
TeamBrainException (base)
├── VectorStoreException (503)
├── RAGEngineException (500)
├── IngestionException (422)
└── EmbeddingException (500)
```

---

## 2. Tech Stack Constraints

### 2.1. FastAPI Patterns
```python
# ✅ MUST: Use APIRouter + Dependency Injection
from fastapi import APIRouter, Depends
from app.api.deps import VectorServiceDep, EmbeddingServiceDep

router = APIRouter()

@router.post("/endpoint")
async def endpoint(
    vector_service: VectorServiceDep,  # Annotated dependency
    embedding_service: EmbeddingServiceDep,
) -> Response:
    ...
```

### 2.2. Async/Await (BẮT BUỘC)
```python
# ✅ MUST: async for all I/O operations
async def process_documents():
    embeddings = await embedding_service.embed_texts(texts)
    await vector_service.add_documents(docs, embeddings)
    result = await rag_engine.generate_answer(query, context)

# ❌ NEVER: Blocking calls in async context
def process_documents():
    requests.post(...)  # Blocks event loop!
    qdrant_client.upsert(...)  # Sync client in async code!
```

### 2.3. Logging (BẮT BUỘC)
```python
# ✅ MUST: Module-level logger
import logging
logger = logging.getLogger(__name__)

logger.info("Processing %d documents", len(docs))
logger.error("Failed to connect: %s", error)
logger.debug("Embedding vector shape: %s", vector.shape)

# ❌ NEVER: print() statements
print("Debug:", result)  # ❌ ABSOLUTELY FORBIDDEN
```

### 2.4. Qdrant Batching (CRITICAL)
Khi upsert nhiều documents, **LUÔN** sử dụng batching để tránh lỗi `400 Payload too large`.

```python
# ✅ MUST: Batch upsert (default batch_size=100)
async def add_documents(
    self,
    documents: List[Dict],
    dense_vectors: List[List[float]],
    sparse_vectors: List[Dict],
    batch_size: int = 100,  # Configurable batch size
) -> int:
    for i in range(0, len(documents), batch_size):
        batch_docs = documents[i:i + batch_size]
        batch_dense = dense_vectors[i:i + batch_size]
        batch_sparse = sparse_vectors[i:i + batch_size]
        
        await self.client.upsert(
            collection_name=self.collection_name,
            points=self._create_points(batch_docs, batch_dense, batch_sparse),
        )

# ❌ NEVER: Single massive upsert
await client.upsert(points=all_10000_points)  # Will fail!
```

---

## 3. Specific Files Knowledge

### 3.1. Git Ingest → `app/services/git_ingestor.py`
Khi user nhắc đến **"Git Ingest"**, **"Clone repo"**, hoặc **"Repository ingestion"**:

**Key Features:**
- Shallow clone (`depth=1`) for speed
- Removes `.git/` after clone
- Mobile-first file filtering (skip `node_modules`, `build/`, `.gradle/`, etc.)
- Language-aware chunking via `RecursiveCharacterTextSplitter`

**Important Constants:**
```python
CHUNK_SIZE = 1500  # Mobile-optimized (smaller for context windows)
CHUNK_OVERLAP = 200  # Context continuity

SKIP_DIRECTORIES = {"node_modules", "build", ".gradle", "Pods", ...}
SKIP_FILE_EXTENSIONS = {".lock", ".exe", ".png", ".jpg", ...}
```

---

### 3.2. Chunking → `app/services/git_ingestor.py`

**Mobile-First Chunking Strategy:**

| File Type | Chunking Method |
|-----------|-----------------|
| `.dart` | Custom `DART_SEPARATORS` (Widget-aware) |
| `.kt`, `.java`, `.swift` | LangChain `Language` enum |
| `.py`, `.js`, `.ts` | LangChain `Language` enum |
| Other text | Default `RecursiveCharacterTextSplitter` |

**Dart-Specific Separators (Flutter/Dart):**
```python
DART_SEPARATORS = [
    "\nclass ",           # Class definition
    "\nabstract class ",  # Abstract class
    "\nmixin ",           # Mixin declaration
    "\nextension ",       # Extension methods
    "\n  Widget build(",  # Flutter build method
    "\n  @override",      # Override annotation
    # ... more semantic separators
]
```

**Usage:**
```python
splitter = self.get_text_splitter(file_path)
chunks = splitter.split_text(content)
```

---

## 4. Quick Reference

### File Locations
```
app/
├── api/
│   ├── chat.py          # /chat endpoint
│   ├── ingest.py        # /ingest, /ingest/git endpoints
│   └── deps.py          # Dependency Injection
├── core/
│   ├── config.py        # Settings (Pydantic)
│   └── exceptions.py    # Custom exceptions
├── services/
│   ├── git_ingestor.py  # Git clone + chunking
│   ├── vector_store.py  # Qdrant operations
│   ├── embedding_service.py  # Dense + Sparse embeddings
│   └── rag_engine.py    # LLM + Prompts
└── schemas/             # Pydantic models
```

### Environment Variables
```bash
QDRANT_URL=http://localhost:6333
OPENROUTER_API_KEY=sk-or-...
COLLECTION_NAME=team_brain
EMBEDDING_MODEL_NAME=all-MiniLM-L6-v2
SPARSE_MODEL_NAME=Qdrant/bm25
```

---

## 5. Code Review Checklist

Before merging any PR:

- [ ] **No `print()` statements** - Use `logger` instead
- [ ] **All I/O is `async`** - No blocking calls
- [ ] **API layer is thin** - Logic in services only
- [ ] **Qdrant operations use batching** - Check `batch_size` param
- [ ] **Exceptions use correct class** - `VectorStoreException`, `RAGEngineException`, etc.
- [ ] **Settings from `app/core/config.py`** - No hardcoded values
