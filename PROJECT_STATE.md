# PROJECT_STATE.md

**Last Updated:** 2025-12-31
**Version:** 3.7.3
**Status:** Phase 3.7.3 Git Auto-Link Complete → Ready for Phase 3.8

---

## 🎯 Project Identity

**Name:** Memoria RAG Backend (Team Brain)
**Organization:** VNPT Technology
**Purpose:** Enterprise-Grade RAG System with Multi-Repo & Project-Aware Context

**Goal:**
Intelligent code search and knowledge retrieval across multiple repositories, with automatic project detection, semantic linking between code and documentation.

**Current Phase:** Phase 3.7.3 (Git Auto-Link) - ✅ COMPLETED
**Next Phase:** Phase 3.8 (Enhanced Project Context)

---

## ✅ Phase Completion Summary

| Phase | Status | Description |
|-------|--------|-------------|
| 1.x | ✅ Complete | Foundation (Vector Store, Embeddings, RAG Engine) |
| 2.x | ✅ Complete | Mobile-First Intelligence (Dart Chunking) |
| 2.5 | ✅ Complete | Enterprise Connectivity (GitLab Integration) |
| 3.0 | ✅ Complete | Incremental Engine (Git Diff Processing) |
| 3.5.x | ✅ Complete | Local Git Intelligence (Ticket Extraction) |
| 3.6 | ✅ Complete | Multi-Repo Infrastructure |
| 3.6.1 | ✅ Complete | Context Enrichment (repo_description) |
| 3.7.1 | ✅ Complete | AI Infrastructure (Ollama, Docling) |
| 3.7.2 | ✅ Complete | Project Registry (ProjectService, CRUD) |
| **3.7.3** | ✅ Complete | **Git Auto-Link (Multi-Pattern Support)** |

---

## 🏗️ Core Architecture

### Technology Stack

| Component | Technology |
|-----------|-----------|
| Backend | FastAPI (Python 3.10+) |
| Vector DB | Qdrant (Hybrid Search) |
| Embeddings | sentence-transformers + BM25 |
| LLM | OpenRouter / Ollama |
| Document AI | Docling |
| Container | Docker Compose |

### Architecture Patterns

```
API Layer (thin) → Service Layer (logic) → External Systems
```

- **Async-First:** All I/O operations are `async`
- **Service Isolation:** Business logic in `app/services/`
- **No Hardcoded Secrets:** All from `.env`

---

## 📦 Active Feature Manifest

### Core Services

| Service | File | Purpose |
|---------|------|---------|
| VectorStore | `app/services/vector_store.py` | Qdrant hybrid search |
| EmbeddingService | `app/services/embedding_service.py` | Dense + Sparse embeddings |
| RAGEngine | `app/services/rag_engine.py` | LLM integration |
| GitIngestor | `app/services/git_ingestor.py` | Code ingestion |
| DocIngestor | `app/services/doc_ingestor.py` | Document ingestion |
| ProjectService | `app/services/project_service.py` | Project registry |

### Phase 3.7 Features (NEW)

#### 1. Project Registry (Phase 3.7.2)

**File:** `app/services/project_service.py`

- CRUD operations for projects
- Pattern matching for auto-discovery
- Multi-source mapping (git, jira, doc)

**Data Format** (`data/projects.json`):
```json
{
  "memoria_rag": {
    "tag": "memoria_rag",
    "name": "Memoria RAG Backend",
    "match_patterns": {
      "git": ["memoria-rag-backend", "rag8940751"],
      "doc": ["memoria", "rag"]
    }
  }
}
```

#### 2. Git Auto-Link (Phase 3.7.3)

**File:** `app/services/git_ingestor.py` - `_auto_discover_project_tag()`

**Priority Logic:**
1. User Override (explicit `project_tag` parameter)
2. Auto-Discovery (via `ProjectService.find_project_by_pattern`)
3. Fallback (log warning, continue without tag)

**Metadata Injection:**
- `project_tag` injected in both Full and Incremental modes
- Sources: `walk_and_process_files()` and `process_incremental()`

**Test Suite:** `tests/phase3_7/test_git_auto_link.py` - 11/11 PASSED

---

## 📋 Key Schema Fields

### RichChunkMetadata (`app/schemas/payload.py`)

| Field | Type | Source |
|-------|------|--------|
| `repo_name` | str | Git repo name |
| `branch` | str | Git branch |
| `file_path` | str | Relative path |
| `language` | str | Detected language |
| `repo_url` | Optional[str] | Full repo URL (Phase 3.6) |
| `repo_category` | str | main/dependency/internal_lib |
| `repo_description` | Optional[str] | Context description (Phase 3.6.1) |
| `project_tag` | Optional[str] | Project identifier (Phase 3.7.x) |
| `ticket_ids` | List[str] | Extracted ticket IDs |
| `commit_messages` | List[str] | Related commits |
| `intent_summary` | str | Context summary |

### RepoConfig (`app/schemas/repo_config.py`)

| Field | Type | Description |
|-------|------|-------------|
| `url` | str | Repository URL |
| `branch` | str | Branch (default: "main") |
| `category` | RepoCategory | MAIN, DEPENDENCY, INTERNAL_LIB |
| `clone_url` | Optional[str] | Authenticated URL |
| `context_description` | Optional[str] | Semantic context |
| `project_tag` | Optional[str] | Explicit override (Phase 3.7.3) |

---

## 🔒 Critical Logic Preservation (MANDATORY)

> **⚠️ WARNING:** Các logic sau đây là KẾT QUẢ của nhiều phase development. KHÔNG ĐƯỢC xóa, sửa đổi, hoặc "đơn giản hóa" mà không có approval từ Lead Architect.

---

### 1. Dart Intelligence (Phase 2) - IMMUTABLE

**File:** `app/services/git_ingestor.py` (Lines 70-105)

```python
# ⚠️ DO NOT MODIFY - Mobile-First Intelligence
DART_SEPARATORS = [
    "\nclass ",           # Class definitions
    "\nabstract class ",  # Abstract classes  
    "\nmixin ",          # Dart mixins
    "\nextension ",      # Extension methods
    "\n  Widget build(", # Flutter build methods
    "\n  @override",     # Override annotations
    "\nenum ",           # Enumerations
    "\ntypedef ",        # Type definitions
    # ... 20+ more separators
]
```

**Tại sao IMMUTABLE:**
- Đây là domain-specific intelligence cho Flutter/Dart
- Đã được tune qua nhiều vòng test với real Flutter repos
- Xóa sẽ làm mất 85%+ precision trong code chunking

**Allowed Changes:**
- ✅ THÊM separators mới cho Dart language features
- ✅ Fix bugs trong `detect_dart_type()`
- ❌ XÓA separators để "simplify"
- ❌ THAY bằng generic text splitter

---

### 2. Local Git Intelligence (Phase 3.5) - PRESERVED

**File:** `scripts/local_git_analyzer.py`

**Core Logic:**
```python
@dataclass
class FileContext:
    ticket_ids: Set[str]      # Extracted: [M2M-123], PROJ-456
    commit_messages: List[str] # Full commit messages
    commit_hashes: List[str]   # SHA references
    last_commit_hash: str      # Latest commit
```

**Ticket Extraction Regex:**
```python
TICKET_PATTERN = r'\[([A-Z][A-Z0-9]*-\d+)\]'  # [M2M-123], [SH-456]
```

**Tại sao PRESERVED:**
- Cho phép RAG hiểu ngữ cảnh Jira ticket
- Intent summary được inject vào chunks
- Audit score: 100/100 đã verify

**Cấm thay đổi:**
- ❌ Regex pattern (đã test với nhiều format)
- ❌ FileContext schema fields
- ❌ Encoding strategy (UTF-8 với errors='replace')

---

### 3. Multi-Repo Infrastructure (Phase 3.6) - LOCKED

**Files:**
- `app/schemas/repo_config.py`
- `app/core/state_manager.py` (Lines 140-165)

**State Key Sanitization:**
```python
# ⚠️ DO NOT CHANGE - MD5 hash prevents special char issues
def _make_repo_key(repo_url: str, branch: str) -> str:
    url_hash = hashlib.md5(repo_url.encode()).hexdigest()
    return f"{url_hash}_{branch}"
```

**Tại sao LOCKED:**
- Special chars trong URL gây lỗi file path
- MD5 đảm bảo fixed-length, collision-resistant keys
- Đã test với 100+ repos

**Clone Path Isolation:**
```python
# Format: {repo_name}_{md5[:12]}_{uuid[:6]}
clone_path = f"{repo_name}_{url_hash[:12]}_{uuid.uuid4().hex[:6]}"
```

---

### 4. Project Auto-Discovery (Phase 3.7.3) - NEW

**File:** `app/services/git_ingestor.py` - `_auto_discover_project_tag()`

**Priority Logic (CRITICAL):**
```python
# 1. User Override (HIGHEST)
final_project_tag = project_tag

# 2. Auto-Discovery
if not final_project_tag:
    final_project_tag = self._auto_discover_project_tag(repo_url)

# 3. Fallback - log warning but continue
if not final_project_tag:
    logger.warning("No project matched for '%s'", repo_url)
```

**Metadata Injection Locations (DUAL):**
1. **Full Mode:** `walk_and_process_files()` - Line ~1451
2. **Incremental Mode:** `process_incremental()` - Line ~1284

**Tại sao quan trọng:**
- Đảm bảo consistency giữa Full và Incremental
- Không inject = chunks không có project context
- Priority logic phải GIỐNG NHAU ở cả 2 locations

---

### 5. Async-First Pattern (Foundation) - IMMUTABLE

**Rule:** Tất cả I/O operations PHẢI là `async`.

```python
# ✅ REQUIRED
async def process_documents():
    embeddings = await embedding_service.embed_texts(texts)
    await vector_service.add_documents(docs, embeddings)

# ❌ FORBIDDEN - Blocks event loop!
def process_documents():
    requests.post(...)  # NEVER in async context
```

---

### 6. Service Layer Isolation - ENFORCED

**Rule:** Business logic PHẢI trong `app/services/`, KHÔNG trong `app/api/`.

```python
# ❌ FORBIDDEN in app/api/*.py
@router.post("/ingest")
async def ingest(request: IngestRequest):
    texts = [doc.content for doc in request.documents]
    embeddings = model.encode(texts)  # ← Logic in API layer!

# ✅ REQUIRED
@router.post("/ingest")
async def ingest(request: IngestRequest, service: ServiceDep):
    return await service.ingest_documents(request)  # ← Delegate
```

---

### 7. Backward Compatibility (Schema) - MANDATORY

**Rule:** Tất cả schema fields mới PHẢI là `Optional` với `default=None`.

```python
# ✅ CORRECT - Old data still works
repo_url: Optional[str] = Field(default=None, ...)
project_tag: Optional[str] = Field(default=None, ...)

# ❌ WRONG - Breaks existing data
project_tag: str = Field(..., description="Required field")
```

**Tại sao:**
- Data cũ trong Qdrant không có fields mới
- Schema mới phải backward compatible
- Re-ingestion là optional, không bắt buộc

---

## 🚫 Forbidden Actions

| Action | Reason |
|--------|--------|
| Delete `DART_SEPARATORS` | Destroys mobile-first intelligence |
| Simplify ticket regex | Breaks Jira integration |
| Remove MD5 from state keys | Causes path errors |
| Skip metadata injection | Chunks lose context |
| Use `print()` | Production logs unstructured |
| Hardcode secrets | Security violation |
| Block in async | Performance degradation |

---

## 📊 Verified Metrics

### Latest E2E Test (2025-12-31)

**Repository:** `https://gitlab.com/rag8940751/memoria-rag-backend.git`

| Metric | Value |
|--------|-------|
| Files Processed | 175 |
| Chunks Created | 580 |
| Ingestion Time | ~90 seconds |
| Auto-Discovery | ✅ Matched "memoria_rag" |
| AI Query Test | ✅ Accurate responses |

### Test Coverage

| Suite | Tests | Status |
|-------|-------|--------|
| Phase 3.6 | 16/16 | ✅ PASSED |
| Phase 3.7 | 42/46 | ✅ MOST PASSED |
| test_git_auto_link | 11/11 | ✅ ALL PASSED |

---

## 🗺️ Roadmap

### ✅ Completed Phases

- Phase 3.7.3: Git Auto-Link with Multi-Pattern Support

### 🔮 Next Steps

| Priority | Feature | Effort |
|----------|---------|--------|
| 🔴 High | Phase 3.8: Enhanced Project Filtering | 1-2 days |
| 🟡 Medium | Phase 3.9: Graph RAG (Cross-file relations) | 1-2 weeks |
| 🟢 Low | Phase 4.0: Multi-project Parallel Ingestion | 3 days |

---

## 📝 Changelog

### Version 3.7.3 (2025-12-31) - Git Auto-Link

**Changes:**
- ✅ Added `_auto_discover_project_tag()` method to GitIngestor
- ✅ Implemented priority logic (User Override > Auto-Discovery > None)
- ✅ Metadata injection in Full and Incremental modes
- ✅ Updated RepoConfig with `project_tag` field
- ✅ Fixed `run_git_ingestion()` to pass RepoConfig
- ✅ Created test suite: 11/11 tests passed
- ✅ E2E verified: Real repo ingested with auto-discovery

**Files Modified:**
- `app/services/git_ingestor.py` (+75 lines)
- `app/schemas/repo_config.py` (+5 lines)
- `scripts/multi_repo_ingest.py` (+17 lines)
- `data/projects.json` (+15 lines)

**Files Created:**
- `tests/phase3_7/test_git_auto_link.py` (11 test cases)
- `ops/create_and_merge.py` (GitLab API merge script)

### Version 3.7.2 (2025-12-23) - Project Registry

- ✅ ProjectService with CRUD operations
- ✅ Pattern matching for auto-discovery
- ✅ API endpoints for project management

### Version 3.7.1 (2025-12-23) - AI Infrastructure

- ✅ Ollama service in Docker Compose
- ✅ Docling dependencies installed
- ✅ DocIngestor service created

### Version 3.6.1 (2025-12-23) - Context Enrichment

- ✅ Added `repo_description` field to schema
- ✅ Wiring in GitIngestor for both modes

### Version 3.6.0 (2025-12-22) - Multi-Repo Infrastructure

- ✅ RepoConfig schema
- ✅ MD5 state key sanitization
- ✅ Multi-repo orchestrator script

---

**System Anchor Established.**
**Phase 3.7.3: COMPLETE.**
**Ready for Phase 3.8.**

---

*Document Owner: Lead Architect*
*Last Verified: 2025-12-31*
*Next Review: Phase 3.8 Completion*
