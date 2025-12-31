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

---

## 6. Critical Logic Preservation (Phases 3.5-3.7)

> ⚠️ **MUST PRESERVE** - These patterns are core to system stability

### 6.1. Phase 3.5.3: Local Git Intelligence

**File:** `app/services/git_ingestor.py` (Lines 1100-1250)

**Critical Pattern: LocalGitAnalyzer Integration**
```python
# ⚠️ MUST PRESERVE: Local Git Analyzer extracts ticket IDs + commit messages
from app.services.local_git_analyzer import LocalGitAnalyzer

# In process_incremental() method:
analyzer = LocalGitAnalyzer(repo_path, repo_name, branch)
file_context_dict = analyzer.build_file_context_dict()

# Inject into metadata:
if file_path in file_context_dict:
    git_context = file_context_dict[file_path]
    base_metadata["ticket_ids"] = git_context.ticket_ids
    base_metadata["commit_messages"] = git_context.commit_messages
    base_metadata["intent_summary"] = git_context.intent_summary
```

**WHY:** Provides contextual intelligence (WHO changed WHAT and WHY) without calling Git API.

---

### 6.2. Phase 3.6: Multi-Repo Infrastructure

**Files:**
- `app/schemas/payload.py` (Lines 62-85)
- `app/schemas/repo_config.py` (entire file - NEW)
- `app/core/state_manager.py` (Line 163: MD5 key sanitization)
- `app/services/git_ingestor.py` (Lines 281, 666, 1370-1380, 1201-1209)

**Critical Pattern 1: State Key Sanitization**
```python
# ⚠️ MUST PRESERVE: MD5 hash để sanitize repo URLs
import hashlib

def _make_repo_key(repo_url: str, branch: str) -> str:
    url_hash = hashlib.md5(repo_url.encode()).hexdigest()
    return f"{url_hash}_{branch}"  # NO special chars (:, /, @)
```

**WHY:** Raw URLs chứa special characters → filesystem/JSON issues.

**Critical Pattern 2: Clone Path Isolation**
```python
# ⚠️ MUST PRESERVE: MD5 + UUID cho strict isolation  
repo_hash = hashlib.md5(repo_url.encode()).hexdigest()[:12]
short_uuid = uuid.uuid4().hex[:6]
clone_path = Path(TEMP_REPOS_DIR) / f"{repo_name}_{repo_hash}_{short_uuid}"
```

**WHY:** Prevents collision khi concurrent clones của cùng repo.

**Critical Pattern 3: Metadata Injection (DUAL LOCATIONS)**
```python
# Location 1: Full Ingest Mode (Lines 1370-1380)
# Location 2: Incremental Mode (Lines 1201-1209)

# ⚠️ MUST BE IDENTICAL in both locations:
if self._repo_config:
    base_metadata["repo_url"] = self._repo_config.url
    base_metadata["repo_category"] = self._repo_config.category.value
    
    # Phase 3.6.1: Context Enrichment
    if self._repo_config.context_description:
        base_metadata["repo_description"] = self._repo_config.context_description
else:
    raise ValueError("repo_url is required...")
```

**WHY:** Full mode vs Incremental mode phải consistent metadata.

**Critical Pattern 4: Backward Compatibility**
```python
# ⚠️ MUST: Optional fields for backward compat
repo_url: Optional[str] = Field(default=None, ...)
repo_description: Optional[str] = Field(default=None, ...)

# Code-level enforcement (in GitIngestor):
if not self._repo_config:
    raise ValueError("RepoConfig required for new ingestions")
```

**WHY:** Old data không có fields mới vẫn phải work.

---

### 6.3. Testing Isolation

**Pattern: Isolated Test Suites**
```python
# ⚠️ MUST: Each phase has isolated test directory
tests/
├── phase3_6/
│   ├── __init__.py  # Empty
│   ├── test_schema_upgrade.py
│   ├── test_state_isolation.py
│   └── test_context_enrichment.py
└── phase3_7/  # Future
    └── ...

# ❌ NEVER: Import from tests/ root
from tests.utils import ...  # Causes pollution

# ✅ ALWAYS: Self-contained fixtures
@pytest.fixture
def state_manager(tmp_path):
    # Create isolated StateManager
    ...
```

**WHY:** Prevent test pollution, enable parallel test runs.

---

## 7. Architecture Decision Records (ADRs)

### ADR-001: Why MD5 for State Keys?

**Decision:** Use MD5 hash instead of raw URLs for state keys.

**Context:**
- Raw URLs contain `:`, `/`, `@` → filesystem issues
- URLs can be very long → readability problems
- Need deterministic keys for same repo

**Consequences:**
- ✅ Fixed-length keys (32 chars)
- ✅ No special characters
- ✅ Collision-resistant (MD5 sufficient for URLs)
- ⚠️ Hash không reversible (store original URL in state data)

**Implementation:** `app/core/state_manager.py:163`

---

### ADR-002: Why Separate Git/Doc Ingestors?

**Decision:** Create separate `DocIngestor` instead of extending `GitIngestor`.

**Context:**
- Git ingestion: Code files, incremental updates, Git history
- Doc ingestion: PDFs, one-time processing, LLM extraction
- Different dependencies (Docling vs GitPython)

**Consequences:**
- ✅ Clean separation of concerns
- ✅ Git logic không bị pollute với PDF logic
- ✅ Independent testing
- ⚠️ Some code duplication (chunking logic) - acceptable tradeoff

**Implementation:** Phase 3.7.2 (planned)

---

### ADR-003: Why Ollama Instead of OpenRouter for Docs?

**Decision:** Use local Ollama for document extraction, OpenRouter for chat.

**Context:**
- Document extraction: Batch processing, cost-sensitive
- Chat: Real-time, quality-sensitive
- Privacy: Documents may be sensitive

**Consequences:**
- ✅ Cost savings (no API calls for extraction)
- ✅ Privacy (docs stay local)
- ✅ Offline processing capability
- ⚠️ Need Docker infrastructure (Ollama service)
- ⚠️ Model management overhead

**Implementation:** Phase 3.7.1 (in progress)

---

## 8. State Management Patterns

### 8.1. File-Based State với FileLock

**File:** `app/core/state_manager.py`

```python
# ⚠️ Pattern: Atomic writes với temp file
from filelock import FileLock

with self.file_lock:
    # Read current state
    current_state = self._read_state_file()
    
    # Modify
    current_state[repo_key] = new_state
    
    # Write atomically
    temp_file = self.state_file.with_suffix('.tmp')
    temp_file.write_text(json.dumps(current_state))
    temp_file.replace(self.state_file)  # Atomic rename
```

**WHY:**
- Concurrent writes không corrupt file
- Atomic rename prevents partial writes
- FileLock ensures process-level synchronization

---

### 8.2. State Schema Evolution

**Pattern: Versioned state with migration**

```python
# Current state structure (v3.6):
{
  "repo_key_md5_hash_branch": {
    "repo_url": "...",  # Original URL
    "branch": "...",
    "last_commit_hash": "...",  # Min 7 chars
    "total_chunks": 100,
    "ingestion_mode": "incremental",
    "last_updated_at": "2025-12-23T00:00:00Z"
  }
}
```

**WHY:** MD5 hash in key, but store original URL for reference.

---

## 9. Component Interaction Rules

### 9.1. Service Dependencies (Dependency Injection)

```
GitIngestor
├── vector_service: VectorService
├── embedding_service: EmbeddingService
├── state_manager: StateManager
└── repo_config: RepoConfig (optional)

DocIngestor (Phase 3.7.2)
├── vector_service: VectorService
├── embedding_service: EmbeddingService
└── ollama_client: OllamaClient
```

**Rules:**
- ✅ Services injected via constructor
- ✅ Services are stateless (except config)
- ❌ Services NEVER create other services internally
- ❌ Circular dependencies forbidden

---

### 9.2. Data Flow: Git Ingestion

```
API Layer (ingest.py)
    ↓
GitIngestor.process_incremental()
    ↓
├─→ StateManager.get_state()  # Check if incremental needed
├─→ LocalGitAnalyzer.build_file_context_dict()  # Extract tickets
├─→ EmbeddingService.embed_texts()  # Generate embeddings
└─→ VectorService.add_documents()  # Store in Qdrant
    ↓
StateManager.update_state()  # Save new commit hash
```

**Critical Points:**
1. State check BEFORE cloning (skip if no changes)
2. LocalGitAnalyzer runs ONCE per ingestion (not per file)
3. Embeddings batched (không per-chunk)
4. State update AFTER successful ingestion

---

## 10. Extension Patterns (For Future Phases)

### 10.1. Adding New Metadata Fields

**Pattern:**
1. Add to `RichChunkMetadata` in `payload.py` as **Optional**
2. Update GitIngestor wiring (2 locations: full + incremental)
3. Add tests in `tests/phase3_X/`
4. Update PROJECT_STATE.md với "Critical Logic to Preserve"

**Example (Phase 3.6.1):**
```python
# Step 1: Schema
repo_description: Optional[str] = Field(default=None, ...)

# Step 2: Wiring (MUST be in 2 places)
if self._repo_config.context_description:
    base_metadata["repo_description"] = self._repo_config.context_description

# Step 3: Test
def test_repo_description_optional(): ...
```

---

### 10.2. Adding New Ingestor Types

**Pattern:**
1. Create new service: `app/services/new_ingestor.py`
2. Reuse existing services (VectorService, EmbeddingService)
3. Add new API endpoint: `app/api/ingest.py`
4. Create isolated test suite: `tests/phaseX_Y/`

**❌ DON'T:**
- Extend GitIngestor for unrelated types (PDF, Excel)
- Modify existing ingestion logic for new types
- Share test fixtures across ingestor types

---

## 11. Debugging Quick Reference

### 11.1. Common Issues

| Issue | Location | Fix |
|-------|----------|-----|
| Metadata missing in Qdrant | `git_ingestor.py:1370, 1201` | Check BOTH wiring locations |
| State not updating | `state_manager.py:246` | Check FileLock, validate commit hash length |
| Clone path collision | `git_ingestor.py:666` | Verify MD5 + UUID generation |
| Test pollution | `tests/phase3_X/` | Ensure isolated fixtures, no shared state |

---

### 11.2. Log Debugging Commands

```bash
# Check state file
cat ingestion_state.json | jq .

# Verify metadata in Qdrant
curl http://localhost:6333/collections/team_brain/points/scroll \
  -d '{"limit": 1, "with_payload": true}' | jq .

# Check Docker logs
docker compose logs -f api

# Run specific test
pytest tests/phase3_6/test_state_isolation.py::test_md5_sanitization -v
```

---

## 12. Pre-Implementation Checklist

Before starting ANY new phase:

- [ ] Read `PROJECT_STATE.md` for current architecture
- [ ] Check "Critical Logic to Preserve" sections
- [ ] Review ADRs for context on past decisions
- [ ] Verify no breaking changes to existing services
- [ ] Plan test isolation strategy
- [ ] Update this document with new patterns

**REMEMBER:** Mỗi phase mới phải document:
1. What was implemented (detailed)
2. Critical logic to preserve (with line numbers)
3. WHY certain decisions were made (ADR)
4. Test coverage strategy

---

## 13. Phase 3.7.1: AI Infrastructure Patterns (PRODUCTION)

### 13.1. PDF Parsing - PyPDFLoader (STABLE STACK)

**✅ MUST USE:**
```python
from langchain_community.document_loaders import PyPDFLoader

# Standard PDF ingestion pattern
loader = PyPDFLoader(pdf_file_path)
documents = loader.load()  # Returns List[Document]

# Each document contains:
# - page_content: str (extracted text from page)
# - metadata: dict (page number, source file path)
```

**Requirements:**
- `pypdf>=3.0.0` in requirements.txt
- System libs: `libgl1`, `poppler-utils` (already installed Phase 3.7.1)
- NO additional model downloads needed

**❌ DON'T USE:**
```python
# Docling full conversion - Runtime ONNX model failure
from docling.document_converter import DocumentConverter
converter = DocumentConverter()  # ❌ Missing model file error
```

**Reference:** `tests/phase3_7/test_pivot_smoke.py::test_pypdf_loader_import_and_basic_parsing`

---

### 13.2. Structured Extraction - Instructor OpenAI Mode

**✅ MUST USE:**
```python
import instructor
from openai import OpenAI
from pydantic import BaseModel

# 1. Define extraction schema
class ProjectInfo(BaseModel):
    name: str
    status: str
    priority: Optional[int] = None

# 2. Initialize Instructor với Ollama OpenAI endpoint
client = instructor.from_openai(
    OpenAI(
        base_url="http://ollama:11434/v1",  # CRITICAL: /v1 suffix for OpenAI compat
        api_key="ollama",  # Dummy key (Ollama doesn't validate)
    ),
    mode=instructor.Mode.JSON,
)

# 3. Extract structured data
result = client.chat.completions.create(
    model="llama3.2:3b",
    messages=[
        {"role": "user", "content": "Extract info: Project Apollo is Active."}
    ],
    response_model=ProjectInfo,  # Type-safe Pydantic model
)

# result is ProjectInfo instance, NOT dict
assert isinstance(result, ProjectInfo)
assert result.name == "Apollo"  # Pydantic field access
```

**Performance Notes:**
- First inference: 3-5 phút (cold start - model load vào RAM)
- Subsequent requests: 5-30 giây (CPU-only inference)
- Model persistence: Kept in memory (8GB RAM recommended, 2GB model size)

**❌ DON'T USE:**
```python
# instructor.from_ollama() - NOT available in current instructor version
client = instructor.from_ollama(...)  # ❌ AttributeError

# langextract - Irresolvable httpx version conflict
import langextract  # ❌ Requires httpx>=0.28.1, ollama needs <0.28.0
```

**Reference:** `tests/phase3_7/test_pivot_smoke.py::test_instructor_openai_mode_extraction`

---

### 13.3. Ollama Native Chat API (Simple Text Generation)

**Use Case:** Khi KHÔNG cần structured output (chỉ cần plain text response)

```python
import ollama

client = ollama.Client(host="http://ollama:11434")  # NO /v1 suffix

response = client.chat(
    model="llama3.2:3b",
    messages=[
        {"role": "user", "content": "Summarize this code..."}
    ],
)

# Response structure
content = response["message"]["content"]  # Plain text string
```

**When to Use:**
- RAG answer generation (không cần JSON schema)
- Text summarization
- Simple Q&A

**When NOT to Use:**
- Cần extract specific fields → Dùng Instructor OpenAI mode
- Cần validate output structure → Dùng Pydantic models

---

### 13.4. Dependency Constraints (Phase 3.7.1 Stable Stack)

**CRITICAL: Hard-pin these versions to avoid conflicts**

```txt
# LangChain Ecosystem (PINNED)
langchain==0.2.0
langchain-core>=0.2.2,<0.3.0  # Relaxed for langchain-openai 0.1.8 compatibility
langchain-community==0.2.0
langchain-openai==0.1.8  # CRITICAL: NOT 0.1.0 (conflict với langchain-core)
langchain-huggingface==0.0.3

# Document Intelligence (PIVOT STRATEGY)
pypdf>=3.0.0  # PyPDFLoader requirement
ollama==0.4.3  # httpx<0.28.0 constraint
instructor>=1.3.0  # Structured extraction via OpenAI mode
docling==1.16.0  # Infrastructure import only (NO runtime conversion)

# Embeddings (STABLE BRIDGE)
sentence-transformers==2.7.0
transformers==4.40.0  # Bridge version for docling + sentence-transformers
numpy<2.0.0  # Binary compatibility (prevent numpy 2.x issues)
```

**Known Conflicts to AVOID:**
```txt
# ❌ langextract (any version)
# → Pulls google-genai requiring httpx>=0.28.1
# → Conflicts with ollama==0.4.3 needing httpx<0.28.0
# → RESOLUTION: Use instructor instead

# ❌ langchain-openai==0.1.0
# → Requires langchain-core<0.2.0
# → Conflicts with langchain==0.2.0
# → FIX: Upgrade to langchain-openai==0.1.8

# ❌ libgl1-mesa-glx (Debian package)
# → Obsolete in Debian Trixie (Python 3.10-slim base image)
# → FIX: Use libgl1 instead
```

---

### 13.5. Testing Best Practices

**Infrastructure Tests (Import Smoke Tests):**
```python
def test_library_import():
    """Verify dependencies installed correctly."""
    import pypdf
    from langchain_community.document_loaders import PyPDFLoader
    import instructor
    import ollama
```

**Runtime Tests (Actual Functionality):**
```python
def test_pdf_parsing_runtime():
    """Test PDF parsing end-to-end."""
    # Create valid PDF file
    with open("/tmp/test.pdf", "wb") as f:
        f.write(VALID_PDF_BYTES)
    
    loader = PyPDFLoader("/tmp/test.pdf")
    docs = loader.load()
    
    assert len(docs) > 0
    assert docs[0].page_content
```

**Reference Files:**
- `tests/phase3_7/test_infra.py` - Infrastructure verification
- `tests/phase3_7/test_pivot_smoke.py` - **Production patterns** (PyPDFLoader + Instructor)
- `tests/phase3_7/test_smoke_runtime.py` - Runtime capability tests

---

### 13.6. Pre-Implementation Checklist (Phase 3.7.2+)

Before implementing PDF/LLM features:

- [ ] Confirm `pypdf>=3.0.0` in requirements.txt
- [ ] Verify Ollama service running: `docker compose ps ollama`
- [ ] Check model availability: `docker compose exec ollama ollama list`
- [ ] Review `tests/phase3_7/test_pivot_smoke.py` for patterns
- [ ] Use `PyPDFLoader`, NOT Docling conversion
- [ ] Use `instructor.from_openai(OpenAI(...))`, NOT `instructor.from_ollama()`
- [ ] Log LLM prompts/responses cho debugging

**REMEMBER:**
- Ollama inference chậm (CPU) → Add timeouts, progress indicators
- Model cold start có thể mất 3-5 phút → Cân nhắc warmup request khi container start
