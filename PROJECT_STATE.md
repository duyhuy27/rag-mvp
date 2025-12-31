# PROJECT_STATE.md

**Last Updated:** 2025-12-23  
**Version:** 3.7.1  
**Status:** Phase 3.7.1 AI Infrastructure Complete → Phase 3.7.2 Document Intelligence Integration Ready

---

## 🎯 Project Identity

**Name:** Memoria RAG Backend (Team Brain)  
**Organization:** VNPT Technology  
**Purpose:** Enterprise-Grade RAG System for Hybrid Mobile Architecture

**Goal:**  
Provide intelligent code search and knowledge retrieval across multiple Flutter/Dart mobile applications in a corporate GitLab environment, with VPN/proxy support and context-aware semantic understanding.

**Current Phase:** Phase 3.7.0 (Document Intelligence) - 🏗️ STARTING  
**Previous Phase:** Phase 3.6.1 (Context Enrichment) - ✅ COMPLETED

---

## 🏗️ Immutable Architecture

> **CRITICAL:** The following architectural decisions are **IMMUTABLE** unless explicitly approved by Lead Architect. Do NOT modify these core patterns without documentation.

### Core Technology Stack

| Component | Technology | Justification | Status |
|-----------|-----------|---------------|--------|
| **Backend Framework** | FastAPI | Async-first, OpenAPI auto-gen, Python 3.10+ | LOCKED |
| **Language Runtime** | Python 3.10+ | Type hints, pattern matching, async/await | LOCKED |
| **Vector Database** | Qdrant | Hybrid search (dense + sparse), payload filtering | LOCKED |
| **Embedding Models** | sentence-transformers + fastembed | Dense: all-MiniLM-L6-v2, Sparse: BM25 | LOCKED |
| **LLM Gateway** | OpenRouter | Multi-provider support (OpenAI, Google, etc.) | CONFIGURABLE |
| **Containerization** | Docker Compose | Development environment, hot-reload support | LOCKED |

### Architecture Patterns (NON-NEGOTIABLE)

#### 1. Async-First Design
```python
# ✅ REQUIRED: All I/O operations MUST be async
async def process_documents():
    embeddings = await embedding_service.embed_texts(texts)
    await vector_service.add_documents(docs, embeddings)

# ❌ FORBIDDEN: Blocking calls in async context
def process_documents():
    requests.post(...)  # NEVER DO THIS
```

#### 2. Service Layer Isolation
```
API Layer (thin) → Service Layer (business logic) → External Systems
```

**Rules:**
- API Layer: Request validation, dependency injection, response formatting ONLY
- Service Layer: All business logic, external service calls, data transformation
- NO business logic in API handlers
- NO direct Qdrant/OpenAI calls outside service layer

#### 3. Network Strategy

**Docker Networking (macOS Development):**
```yaml
# CURRENT STATE (Phase 2.5):
services:
  qdrant:
    ports:
      - "6333:6333"  # Bridge network with explicit mapping
  api:
    ports:
      - "8000:8000"
    environment:
      - QDRANT_URL=http://qdrant:6333  # Service name in bridge network
```

**Rationale:** `network_mode: host` does NOT work on macOS Docker Desktop. Use bridge network with explicit port mappings.

**VPN/Proxy Support:**
```yaml
environment:
  - HTTP_PROXY=${HTTP_PROXY:-}    # Passthrough from host
  - HTTPS_PROXY=${HTTPS_PROXY:-}
  - NO_PROXY=${NO_PROXY:-}
```

#### 4. Ingestion Strategy: Mobile-First Chunking

**Philosophy:** Optimize for mobile code understanding, not generic text.

**Implementation:**
- **Chunk Size:** 1500 characters (mobile screen-optimized)
- **Overlap:** 200 characters (context continuity)
- **Language-Aware Splitters:** LangChain `RecursiveCharacterTextSplitter` with language detection

**CRITICAL PRESERVATION:** Dart Intelligence (see Feature Manifest below)

---

## 📦 Feature Manifest

> **ACCURACY REQUIREMENT:** This section reflects the ACTUAL state of the codebase as of Phase 2.5 completion. Do NOT speculate or add unimplemented features.

### ✅ Phase 1: Foundation (COMPLETED)

#### Feature: Vector Store Integration
- **File:** `app/services/vector_store.py`
- **Status:** ✅ PRODUCTION
- **Capabilities:**
  - Hybrid search (dense + sparse vectors)
  - Batch upsert with configurable batch size (default: 100)
  - Health check and collection management
  - Payload filtering support

#### Feature: Embedding Pipeline
- **File:** `app/services/embedding_service.py`
- **Status:** ✅ PRODUCTION
- **Models:**
  - Dense: `all-MiniLM-L6-v2` (384 dimensions)
  - Sparse: `Qdrant/bm25` (lexical matching)
- **Performance:** ~33 chunks/second on CPU

#### Feature: RAG Engine
- **File:** `app/services/rag_engine.py`
- **Status:** ✅ PRODUCTION
- **Capabilities:**
  - LLM integration via LangChain (OpenRouter/OpenAI)
  - Context retrieval (top-k hybrid search)
  - Prompt engineering with retrieval context
  - Streaming response support

### ✅ Phase 2: Mobile-First Intelligence (COMPLETED)

#### Feature: Dart Intelligence
- **File:** `app/services/git_ingestor.py` (Lines 70-105, 530-570)
- **Status:** ✅ PRODUCTION - **IMMUTABLE LOGIC**
- **Capabilities:**
  - Custom `DART_SEPARATORS` for semantic chunking:
    ```python
    DART_SEPARATORS = [
        "\nclass ",           # Class definitions
        "\nabstract class ", # Abstract classes
        "\nmixin ",          # Dart mixins
        "\nextension ",      # Extension methods
        "\n  Widget build(", # Flutter build methods
        "\n  @override",     # Override annotations
        # ... 20+ more semantic separators
    ]
    ```
  - `dart_type` detection (widget, model, controller, screen, test, util, code)
  - Preserves docstrings and comments
  - Flutter-specific patterns (StatefulWidget, StatelessWidget, etc.)

**⚠️ CRITICAL CONSTRAINT:** This logic was added in Phase 2 and **MUST NOT be removed or simplified** during refactoring. It represents domain-specific intelligence crucial for mobile code understanding.

#### Feature: Mobile-Optimized File Filtering
- **File:** `app/services/git_ingestor.py` (Lines 85-155)
- **Status:** ✅ PRODUCTION
- **Skip Patterns:**
  - Build artifacts: `build/`, `.gradle/`, `Pods/`, `DerivedData/`
  - Dependencies: `node_modules/`, `.flutter-plugins`
  - Binary files: `.png`, `.jpg`, `.so`, `.dylib`
  - Lock files: `.lock`, `package-lock.json`
- **Result:** ~57% file reduction, index only source code

### ✅ Phase 2.5: Enterprise Connectivity (COMPLETED)

#### Feature: GitLab Enterprise Integration
- **Files:** 
  - `app/services/gitlab_service.py` (NEW)
  - `app/api/deps.py` (Enhanced)
  - `app/api/ingest.py` (New endpoint)
- **Status:** ✅ PRODUCTION
- **Capabilities:**
  - Async httpx client with configurable SSL (`GITLAB_VERIFY_SSL`)
  - Pagination support (100 projects per page)
  - Group project listing: `GET /api/v1/gitlab/groups/{group_id}/projects`
  - OAuth2 token injection for authenticated cloning
  - VPN proxy support via environment variables

#### Feature: Authenticated Clone
- **File:** `app/services/git_ingestor.py` (Lines 624-674)
- **Status:** ✅ PRODUCTION
- **Implementation:**
  ```python
  def clone_repository(
      repo_url: str,
      branch: str = "main",
      clone_url: Optional[str] = None,  # NEW in Phase 2.5
  ):
      actual_clone_url = clone_url if clone_url else repo_url
      git.Repo.clone_from(actual_clone_url, ...)
  ```
- **Backward Compatible:** Existing callers unaffected

#### Feature: Context-Aware Metadata
- **File:** `app/services/git_ingestor.py` (Lines 708-783)
- **Status:** ✅ PRODUCTION
- **Implementation:**
  ```python
  base_metadata = {
      "context_description": context_description or "",  # NEW
      "dart_type": dart_type,  # PRESERVED from Phase 2
      "language": language,
      "file_path": relative_path,
      # ... other fields
  }
  ```
- **Purpose:** Enable domain-specific retrieval (e.g., "mobile payment module")

#### Feature: Interactive CLI Tool
- **File:** `scripts/setup_brain.py` (NEW)
- **Status:** ✅ PRODUCTION
- **Dependencies:** `questionary>=2.0.0`, `rich>=13.0.0`
- **Workflow:**
  1. Input GitLab Group ID
  2. Fetch projects (via API)
  3. Multi-select projects (checkbox UI)
  4. Input context description per project
  5. Input GitLab token (password field)
  6. Batch ingestion with progress tracking
  7. Results summary (success/failure)

#### Feature: Schema Validation Enhancement
- **File:** `app/schemas/git_ingest.py` (Lines 42-68)
- **Status:** ✅ PRODUCTION
- **Change:** Relaxed URL validation to support custom GitLab instances
  ```python
  # OLD: Hardcoded gitlab.com only
  # NEW: Accept any Git URL (https://, http://, git@)
  valid_patterns = ["https://", "http://", "git@"]
  ```

### ✅ Phase 3: Incremental Engine \u0026 Local Git Intelligence (COMPLETED)

#### Phase 3.0: Git Diff Incremental Processing
- **Files:** `app/services/git_ingestor.py` (Lines 852-1207), `app/core/state_manager.py` (NEW)
- **Status:** ✅ PRODUCTION
- **Capabilities:**
  - **Auto Mode Detection:**
    - First Run → Full Ingest
    - Same commit → Skip
    - Different commit → Incremental (git diff)
  - **State Management:** SQLite-based tracking per (repo_url, branch)
  - **Git Diff Strategy:** 2-dot range (`A..B`) for Linear History
  - **File Operations:**
    - Added/Modified files → Re-chunk \u0026 index
    - Deleted files → Remove old vectors
    - Renamed files → Delete old + Index new
  - **Fallback:** Full ingest on force push detection

**Key Method:** `process_incremental(repo_url, branch, clone_url, context_description, file_context_map)`

#### Phase 3.5.1: Multi-MR Context Analysis
- **File:** `scripts/multi_mr_context_analyzer.py` (NEW)
- **Status:** ✅ PRODUCTION
- **Capabilities:**
  - Fetch multiple Merge Requests for a repo via GitLab API
  - Extract per-file context from MR descriptions
  - Build `file_context_map: Dict[str, str]` for priority metadata
  - Inject MR-specific context into `context_description` field
- **Integration:** GitIngestor accepts optional `file_context_map` parameter

**Use Case:** "Show code changes related to Payment Gateway MR #123"

#### Phase 3.5.2: Local Git Intelligence
- **File:** `scripts/local_git_analyzer.py` (NEW)
- **Status:** ✅ PRODUCTION - **Audit Score: 100/100**
- **Capabilities:**
  - **Ticket Extraction:** Regex pattern for `[M2M-123]`, `PROJ-456`, etc.
  - **Commit Traversal:** Per-commit analysis with `git show --name-only` (no diff range)
  - **File Context Mapping:** Aggregate ticket_ids + commit_messages per file
  - **Intent Summary:** Format: `"Context: [TICKET] msg; [TICKET2] msg2"`
  - **Encoding Safety:** UTF-8 decode with `errors='replace'`
  - **UX:** Rich progress bars with `rich.progress.track`

**Schema:**
```python
@dataclass
class FileContext:
    ticket_ids: Set[str]
    commit_messages: List[str]
    commit_hashes: List[str]
    last_commit_hash: str
```

**Verification:** `tests/verify_phase_3_5_2_scoring.py` - All 5 rubric items passed

#### Phase 3.5.3: Robust Analyzer Integration
- **Files:** 
  - `scripts/local_git_analyzer.py` (Refactored)
  - `app/services/git_ingestor.py` (Enhanced)
  - `tests/verify_ingestor_integration.py` (NEW)
- **Status:** ✅ PRODUCTION
- **Capabilities:**
  - **First Run Support:** `since_hash: Optional[str]` parameter
    - `None` → Full history scan (`git log {current_hash}`)
    - `str` → Incremental scan (`git log {since}..{current}`)
  - **Non-Blocking Integration:** Try/except wrapper ensures analyzer failure doesn't crash ingestion
  - **Metadata Injection:** 
    ```python
    base_metadata["ticket_ids"] = list(context.ticket_ids)  # List[str]
    base_metadata["commit_messages"] = context.commit_messages  # List[str]
    base_metadata["intent_summary"] = context.to_intent_summary()  # str
    ```
  - **Full \u0026 Incremental Coverage:** Metadata injection in both `walk_and_process_files` and incremental loop

**Verification:**
- Test 1: First Run Full History Scan → ✅ Extracted both tickets (M2M-123, M2M-456)
- Test 2: Incremental Mode → ✅ Extracted only 2nd commit ticket

### ✅ Phase 3.6: Multi-Repo Infrastructure (COMPLETED)

**Goal:** Nâng cấp hệ thống để hỗ trợ nạp nhiều Repository (Main App + SDKs + Dependencies) vào cùng một Vector Collection với metadata phân loại rõ ràng.

**Status:** ✅ PRODUCTION - **Tests: 16/16 PASSED**  
**Completion Date:** 2025-12-22  
**Implementation Time:** ~2.5 hours (estimated 6 hours)

#### Core Components Delivered

**1. Schema Upgrade** - Backward Compatible
- **File:** `app/schemas/payload.py` (Lines 54-69)
- **Added Fields:**
  ```python
  repo_url: Optional[str] = Field(
      default=None,  # Backward compatible - old data still works
      description="Full repository URL to disambiguate across repos",
  )
  repo_category: str = Field(
      default="main",
      description="Repository category: main | dependency | internal_lib",
  )
  ```
- **Code-Level Enforcement:** GitIngestor validates `repo_url` is not None for new ingestions
- **Migration Strategy:** Old chunks without `repo_url` still searchable, recommend re-ingestion

**2. Repository Configuration Model**
- **File:** `app/schemas/repo_config.py` (NEW - 115 lines)
- **Components:**
  - `RepoCategory` Enum: MAIN, DEPENDENCY, INTERNAL_LIB
  - `RepoConfig` Model: url, branch, category, clone_url, context_description
- **Usage:**
  ```python
  config = RepoConfig(
      url="https://gitlab.com/enterprise/mobile-app.git",
      category=RepoCategory.MAIN,
  )
  ingestor = GitIngestor(repo_config=config)
  ```

**3. State Management - MD5 Sanitization**
- **File:** `app/core/state_manager.py` (Lines 140-165)
- **Tech Lead Adjustment Applied:**
  ```python
  # Before: Raw URL with special chars
  key = f"{repo_url}_{branch}"
  
  # After: MD5 hash sanitization
  url_hash = hashlib.md5(repo_url.encode()).hexdigest()
  key = f"{url_hash}_{branch}"
  ```
- **Benefits:** Fixed-length keys, no special characters (`:`, `/`, `@`), collision-resistant

**4. GitIngestor Multi-Repo Support**
- **File:** `app/services/git_ingestor.py` (+150 lines modified)
- **Changes:**
  - Constructor accepts `repo_config: Optional[RepoConfig]` (Line 281)
  - Clone path isolation: `{repo_name}_{md5_hash[:12]}_{uuid[:6]}` (Lines 663-668)
  - Metadata injection - Full mode (Lines 1357-1370)
  - Metadata injection - Incremental mode (Lines 1200-1210)
- **Phase 3.5.3 Preservation:** Local Git Analyzer logic (ticket_ids, commit_messages) INTACT

**5. Multi-Repo Orchestrator**
- **File:** `scripts/multi_repo_ingest.py` (NEW - 350 lines)
- **Features:**
  - JSON config file support
  - Rich progress tracking with progress bars
  - Concurrent ingestion
  - Dry-run mode
  - Aggregate statistics
- **CLI:**
  ```bash
  python scripts/multi_repo_ingest.py --config repos.json
  python scripts/multi_repo_ingest.py --use-defaults --dry-run
  ```

**6. Test Suite - Isolated in `tests/phase3_6/`**
- **Files:** 3 test files, 16 test cases
- **Coverage:**
  - `test_schema_upgrade.py`: 9 tests (backward compat, validation, RepoConfig)
  - `test_state_isolation.py`: 7 tests (MD5 keys, multi-repo isolation)
  - `test_multi_repo_flow.py`: Lightweight integration tests
- **Result:** ✅ **16/16 PASSED** (2025-12-22)

#### Tech Lead Adjustments - All Implemented ✅

| Adjustment | Implementation | File |
|------------|----------------|------|
| Schema Backward Compatibility | `repo_url: Optional[str] = None` | payload.py:54 |
| State Key Sanitization | MD5 hash in `_make_repo_key()` | state_manager.py:163 |
| Clone Path Safety | MD5 + UUID isolation | git_ingestor.py:666 |
| Test Isolation | No imports from `tests/` root | tests/phase3_6/* |

#### Verification Metrics

```bash
# Test Results (2025-12-22 23:58)
pytest tests/phase3_6/ -v
======================== 16 passed, 10 warnings in 0.06s ========================

# Code Changes
Files Modified: 3 (payload.py, state_manager.py, git_ingestor.py)
Files Created: 6 (repo_config.py, multi_repo_ingest.py, 3 test files, __init__.py)
Total Lines: ~1055
```

#### Critical Constraints Met

- ✅ Phase 3.5.3 Local Git Analyzer logic PRESERVED
- ✅ Backward compatibility với data cũ
- ✅ No breaking changes to existing APIs
- ✅ All tests passing

---

### ✅ Phase 3.6.1: Context Enrichment (COMPLETED)

**Goal:** Bổ sung ngữ nghĩa cho Multi-Repo Infrastructure. Cho phép gán mô tả (Description) cho từng Repo trong file Config JSON và lưu vào Metadata của Vector.

**Status:** ✅ PRODUCTION - **Tests: 23/23 PASSED** (16 old + 7 new)  
**Completion Date:** 2025-12-23  
**Implementation Time:** ~30 minutes (estimated 1 hour - under budget!)

#### Core Implementation

**1. Schema Extension** - `app/schemas/payload.py` (Line 77-85)
```python
# === Phase 3.6.1: Context Enrichment ===
repo_description: Optional[str] = Field(
    default=None,
    description="Repository context description (e.g., Payment SDK, Core IoT Library)",
    examples=[
        "Payment gateway SDK for VNPT Pay",
        "Core IoT library for device management",
    ],
)
```

**Critical Logic to Preserve:**
- Field MUST be Optional (backward compatibility)
- Default = None (không break existing data)

---

**2. GitIngestor Wiring** - `app/services/git_ingestor.py`

**Location 1: Full Ingest Mode (Lines 1370-1380)**
```python
# Phase 3.6: Multi-Repo Infrastructure
if self._repo_config:
    base_metadata["repo_url"] = self._repo_config.url
    base_metadata["repo_category"] = self._repo_config.category.value
    
    # Phase 3.6.1: Context Enrichment
    if self._repo_config.context_description:
        base_metadata["repo_description"] = self._repo_config.context_description
else:
    raise ValueError("repo_url is required...")
```

**Location 2: Incremental Mode (Lines 1201-1209)**
```python
# Same wiring logic cho incremental ingestion
if self._repo_config:
    base_metadata["repo_url"] = self._repo_config.url
    base_metadata["repo_category"] = self._repo_config.category.value
    
    if self._repo_config.context_description:
        base_metadata["repo_description"] = self._repo_config.context_description
else:
    raise ValueError("repo_url is required...")
```

**Critical Logic to Preserve:**
- ⚠️ **Conditional Check:** Chỉ set field nếu `context_description` not None
- ⚠️ **Placement:** Phải inject AFTER repo_url/repo_category validation
- ⚠️ **Consistency:** Logic PHẢI giống nhau ở 2 locations (full + incremental)

---

**3. Test Coverage** - `tests/phase3_6/test_context_enrichment.py`

**7 Test Cases:**
1. ✓ Backward compatibility (field optional)
2. ✓ Schema validation với context value
3. ✓ Multiple examples (4 use cases)
4. ✓ None vs empty string behavior
5. ✓ RepoConfig integration
6. ✓ Optional field in config
7. ✓ Context với different categories

**Test Results:** 7/7 PASSED (2025-12-23)

---

#### Data Flow Diagram

```
JSON Config (repos.json)
    ↓
RepoConfig.context_description
    ↓
GitIngestor.__init__(repo_config)
    ↓
walk_and_process_files() / process_incremental()
    ↓
base_metadata["repo_description"]
    ↓
VectorService.add_documents()
    ↓
Qdrant Payload (searchable metadata)
```

---

#### Usage Example

**Config File:**
```json
{
  "repos": [
    {
      "url": "https://gitlab.com/vnpt/payment-sdk.git",
      "category": "dependency",
      "context_description": "Payment gateway SDK for VNPT Pay - handles transactions, refunds, and billing"
    },
    {
      "url": "https://gitlab.com/vnpt/mobile-app.git",
      "category": "main",
      "context_description": "Flutter mobile banking app for VNPT customers with biometric authentication"
    }
  ]
}
```

**Resulting Metadata:**
```python
{
    "repo_url": "https://gitlab.com/vnpt/payment-sdk.git",
    "repo_category": "dependency",
    "repo_description": "Payment gateway SDK for VNPT Pay - handles transactions, refunds, and billing",
    # ... other fields
}
```

---

#### Critical Constraints Met

- ✅ Zero breaking changes (Optional field)
- ✅ Backward compatible với existing configs
- ✅ No regressions (Phase 3.6.0 tests still pass 16/16)
- ✅ Data flow preserved từ Config → Metadata

---

### 🔄 Phase 3.7: Document Intelligence (IN PROGRESS)

**Goal:** Xây dựng `DocIngestor` để xử lý tài liệu kỹ thuật (PDF, Excel, SRS) và extract structured knowledge.

**Status:** 🏗️ Phase 3.7.1 STARTING  
**Strategy Change:** Split into two sub-phases to ensure stability.

> [!IMPORTANT]
> **Why Split into 3.7.1 + 3.7.2?**
> 
> Document processing requires heavy dependencies (Docling, OCR, LLM) that can cause Docker/system issues.
> Separating Infrastructure setup (3.7.1) from Logic implementation (3.7.2) ensures:
> - Clean rollback if infrastructure fails
> - Isolated testing of each layer
> - Better debugging experience

---

#### 🏗️ Phase 3.7.1: AI Infrastructure Setup (CURRENT FOCUS)

**Goal:** Chuẩn bị môi trường Docker và System Dependencies để chạy các thư viện xử lý tài liệu hạng nặng.

**Status:** 🏗️ STARTING  
**Estimated Effort:** 2-3 hours

**Scope:**

**1. Docker Hardening** - `Dockerfile`
- Install system dependencies cho Docling:
  - `libgl1-mesa-glx` - OpenGL support (PDF rendering)
  - `poppler-utils` - PDF manipulation (`pdftotext`, `pdfinfo`)
  - `tesseract-ocr` - OCR engine (optional, for scanned PDFs)
  - `libreoffice` - Excel/DOCX conversion (optional)
- Update base image nếu cần (hiện tại: `python:3.13-slim`)

**2. Local LLM Integration** - `docker-compose.yml`
- Add `ollama` service:
  ```yaml
  ollama:
    image: ollama/ollama:latest
    container_name: memoria-ollama
    volumes:
      - ollama_data:/root/.ollama  # Persist models
    ports:
      - "11434:11434"
    restart: unless-stopped
  ```
- Configure health checks
- Network connectivity với RAG API

**3. Dependency Management** - `requirements.txt`
- Add document processing libraries:
  - `docling>=1.0.0` - PDF/DOCX/Excel parsing với layout preservation
  - `ollama` - Python client cho Ollama API
  - `python-magic` - File type detection
  - `PyMuPDF` (fitz) - Advanced PDF operations (optional)

**4. Auto-Provisioning Script** - `scripts/provision_ollama.sh`
- Auto-pull LLM models on startup:
  ```bash
  ollama pull llama3.2:3b     # Lightweight model (3B params)
  ollama pull gemma2:2b       # Alternative (2B params)
  ```
- Health check script
- Model verification

**Verification:**
```bash
# 1. Docker build succeeds
docker compose build api

# 2. Ollama service healthy
docker compose up -d ollama
curl http://localhost:11434/api/tags  # List models

# 3. Dependencies installed
docker compose exec api python -c "import docling; print(docling.__version__)"
```

**Constraints:**
- ✅ Không break existing services (Qdrant, API)
- ✅ Docker image size < 2GB (keep lean)
- ✅ Ollama models auto-download on first run

---

#### 🔮 Phase 3.7.2: Intelligent Pipeline & Project Tagging (PLANNED)

**Goal:** Xây dựng logic Ingestion thông minh và cơ chế quản lý theo dự án.

**Status:** ⏳ PENDING (Blocked by 3.7.1)  
**Estimated Effort:** 3-4 hours

**Architecture:**

```
┌─────────────────────────────────────────────────────────┐
│  Document Intelligence Pipeline (Phase 3.7.2)           │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Input: PDF/Excel/DOCX File                             │
│    ↓                                                    │
│  1. PARSING (Docling)                                   │
│     PDF/Excel/Docx → Markdown + Metadata                │
│     • Table extraction (preserve structure)             │
│     • Image OCR (tesseract)                             │
│     • Layout preservation (headers, sections)           │
│    ↓                                                    │
│  2. EXTRACTION (LLM-based via Ollama)                   │
│     Markdown → Structured Data                          │
│     • Module identification                             │
│     • API specification extraction                      │
│     • Business logic mapping                            │
│     • Citation tracking (page numbers)                  │
│    ↓                                                    │
│  3. CHUNKING (Smart segmentation)                       │
│     Long Documents → Manageable Chunks                  │
│     • Section-aware splitting                           │
│     • Overlap for context continuity                    │
│    ↓                                                    │
│  4. STORAGE (Qdrant)                                    │
│     Structured Data → RichChunkMetadata + Extensions    │
│     • project_tag (REQUIRED)                            │
│     • page_number, document_type                        │
│     • section_title, table_context                      │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

**Scope:**

**1. Schema Extension** - `app/schemas/payload.py`
```python
# Phase 3.7.2: Document Intelligence
project_tag: str = Field(
    ...,  # REQUIRED field
    description="Project identifier for document grouping",
    examples=["smarthome_v1", "camera_ai", "payment_gateway"],
)
page_number: Optional[int] = Field(
    default=None,
    description="Page number in source document",
)
document_type: str = Field(
    default="unknown",
    description="Document type: pdf | excel | docx | srs",
)
section_title: Optional[str] = Field(
    default=None,
    description="Section/chapter title from document structure",
)
table_context: Optional[str] = Field(
    default=None,
    description="Context for tables (auto-generated caption)",
)
```

**2. DocIngestor Service** - `app/services/doc_ingestor.py` (NEW)

**Key Methods:**
```python
class DocIngestor:
    def __init__(
        self,
        vector_service: VectorService,
        embedding_service: EmbeddingService,
        ollama_client: OllamaClient,
    ):
        ...
    
    async def parse_document(self, file_path: Path) -> DoclingResult:
        """Parse PDF/Excel/DOCX → Markdown with metadata."""
        
    async def extract_structure(self, markdown: str, project_tag: str) -> List[Entity]:
        """Use LLM to extract structured entities."""
        
    async def chunk_smart(self, content: str, metadata: dict) -> List[Chunk]:
        """Section-aware chunking with overlap."""
        
    async def process_document(
        self,
        file_path: Path,
        project_tag: str,
        context_description: Optional[str] = None,
    ) -> IngestionResult:
        """Full pipeline: Parse → Extract → Chunk → Store."""
```

**3. CLI Tool** - `scripts/ingest_docs.py` (NEW)

**Usage:**
```bash
# Ingest single file
python scripts/ingest_docs.py \
  --file docs/SRS_Camera_Module.pdf \
  --tag "camera_ai" \
  --description "Camera module specification for AI detection"

# Ingest directory
python scripts/ingest_docs.py \
  --dir docs/smarthome/ \
  --tag "smarthome_v1" \
  --pattern "*.pdf"

# With specific model
python scripts/ingest_docs.py \
  --file requirements.xlsx \
  --tag "project_alpha" \
  --model "llama3.2:3b"
```

**4. LLM Prompt Templates** - `app/prompts/doc_extraction.py` (NEW)

**Example Prompt:**
```python
ENTITY_EXTRACTION_PROMPT = """
You are analyzing technical documentation. Extract the following:

1. **Modules**: Major components or subsystems mentioned
2. **APIs**: Function signatures, endpoints, or interfaces
3. **Business Logic**: Key workflows or decision trees
4. **Citations**: Reference the exact page number for each finding

Document Section:
{markdown_chunk}

Return JSON format:
{{
  "modules": [...],
  "apis": [...],
  "logic": [...],
  "citations": {{"module_name": "page 12"}}
}}
"""
```

**Critical Logic to Preserve:**

- ⚠️ **Project Tag Enforcement:** Every document chunk MUST have `project_tag`
- ⚠️ **Backward Compat:** Existing Git ingestion unaffected (different code path)
- ⚠️ **LLM Fallback:** If Ollama fails, fallback to simpler chunking (no extraction)
- ⚠️ **File Type Detection:** Use `python-magic` for accurate type detection

**Constraints:**

- **Performance:** Process 20-page PDF in < 60 seconds
- **Preservation:** Không break Git Ingestor logic (Phase 3.6.x)
- **Reusability:** Dùng lại `VectorService`, `EmbeddingService`
- **Testing:** Bắt buộc có test suite `tests/phase3_7/`

**Blockers:**

- Phase 3.7.1 must complete first
- Sample documents needed for testing

**Next Steps (After 3.7.1):**

1. Design LLM prompt templates
2. Build DocIngestor MVP
3. Test với sample PDF/Excel
4. Integration với existing pipeline
5. Create test suite

---

## 🚫 Critical Constraints

> **ENFORCEMENT LEVEL: MANDATORY**  
> Violations of these constraints will corrupt the system or break production deployments.

### 1. Code Quality Constraints

#### CQ-1: No Print Statements
```python
# ❌ FORBIDDEN
print("Debug:", result)

# ✅ REQUIRED
import logging
logger = logging.getLogger(__name__)
logger.info("Processing result: %s", result)
```

**Rationale:** Production logs must be structured, filterable, and include timestamps/levels.

#### CQ-2: Async Purity
```python
# ❌ FORBIDDEN: Blocking in async context
async def bad_function():
    requests.get("http://...")  # Blocks event loop!

# ✅ REQUIRED
async def good_function():
    async with httpx.AsyncClient() as client:
        await client.get("http://...")
```

**Rationale:** Blocking calls in async code destroy concurrency benefits and cause performance degradation.

#### CQ-3: Type Hints (Python 3.10+)
```python
# ✅ REQUIRED
def process_chunks(chunks: List[Dict[str, Any]]) -> int:
    ...

# ❌ DISCOURAGED (legacy code acceptable, new code must have hints)
def process_chunks(chunks):
    ...
```

### 2. Architecture Constraints

#### AC-1: Dart Splitter Preservation
**Rule:** The `DART_SEPARATORS` list and `detect_dart_type()` logic in `git_ingestor.py` are **IMMUTABLE**.

**Justification:** Phase 2 investment in mobile-first intelligence. Removing this would regress system quality for the primary use case (Flutter/Dart codebases).

**Allowed Changes:**
- Add new separators (e.g., for new Dart language features)
- Fix bugs in `dart_type` detection
- Performance optimizations that preserve behavior

**Forbidden Changes:**
- Deleting separators to "simplify"
- Replacing custom logic with generic text splitter
- Removing `dart_type` metadata field

#### AC-2: Service Layer Isolation
**Rule:** Business logic MUST reside in `app/services/`, NOT in `app/api/`.

**Enforcement:**
```python
# ❌ FORBIDDEN in app/api/*.py
@router.post("/ingest")
async def ingest(request: IngestRequest):
    texts = [doc.content for doc in request.documents]
    embeddings = model.encode(texts)  # ← Business logic in API layer!
    
# ✅ REQUIRED
@router.post("/ingest")
async def ingest(request: IngestRequest, service: ServiceDep):
    return await service.ingest_documents(request)  # ← Delegate to service
```

#### AC-3: No Hardcoded Credentials
**Rule:** Secrets MUST come from environment variables, NEVER hardcoded.

**Enforcement:**
```python
# ❌ FORBIDDEN
OPENAI_API_KEY = "sk-proj-xxxxx"

# ✅ REQUIRED
from app.core.config import get_settings
settings = get_settings()
api_key = settings.openai_api_key  # From .env
```

**Validation:** Pre-commit hook scans for patterns like `sk-`, `glpat-`, `Bearer ` in code.

### 3. Security & Configuration Management

#### SC-1: Environment File Structure
**Rule:** Use ONLY `.env.example` as the template. NEVER commit `.env` to git.

**Current Structure (Phase 2.5):**
```
.env.example     ← Template with dummy values (COMMITTED to git)
.env             ← Real credentials (NEVER commit, in .gitignore)
```

**Workflow:**
```bash
# Setup new environment
cp .env.example .env
# Edit .env with real credentials
vim .env
# Verify .env is ignored
git status  # Should NOT show .env
```

**Enforcement:**
- `.gitignore` contains `.env` (line 42)
- Pre-commit hook checks for `.env` in staging area
- CI/CD fails if `.env` detected in commits

#### SC-2: Configuration Documentation Standard
**Rule:** ALL environment variables MUST be documented in `.env.example` with:
- Purpose description
- Example/default value
- Where to get the value (for API keys)
- Valid options (for enums)

**Example (Good):**
```bash
# LLM Model Selection
# Options: gpt-3.5-turbo, gpt-4, gpt-4-turbo, claude-3-opus
# Default: gpt-3.5-turbo (fastest, cheapest)
LLM_MODEL=gpt-3.5-turbo
```

**Example (Bad):**
```bash
LLM_MODEL=gpt-3.5-turbo  # ← No documentation!
```

#### SC-3: Secret Rotation Policy
**Rule:** If `.env` is accidentally committed, assume credentials are compromised.

**Response Protocol:**
1. Immediately rotate ALL exposed credentials
2. Remove `.env` from git history: `git filter-branch` or BFG Repo-Cleaner
3. Update `.gitignore` to prevent recurrence
4. Notify security team (if corporate environment)

**Last Incident:** 2025-12-22 (Phase 2.5 cleanup)  
**Action Taken:** `git rm --cached .env`, rotated tokens, updated `.gitignore`

### 4. Deployment Constraints

#### DC-1: Environment Parity
**Rule:** `.env.example` MUST mirror `.env` structure (with dummy values).

**Rationale:** Onboarding new developers and deployment to new environments.

#### DC-2: Docker Networking Strategy
**Rule:** Use bridge network with explicit port mappings for macOS/Windows. `network_mode: host` ONLY for Linux production.

**Current State (Phase 2.5):**
```yaml
# macOS Development (CURRENT)
services:
  api:
    ports:
      - "8000:8000"
    environment:
      - QDRANT_URL=http://qdrant:6333

# Linux Production (FUTURE)
services:
  api:
    network_mode: host
    environment:
      - QDRANT_URL=http://localhost:6333
```

**Action Required:** Document deployment platform in README before changing.

---

## 🗺️ Roadmap & Next Actions

### Immediate Next: Phase 3.6 - Multi-Repo Infrastructure

**Objective:** Enable ingestion of multiple repositories into a single vector collection for unified search across main app + SDKs + dependencies.

**Scope:**
1. Schema upgrade: Add `repo_category` and `repo_url` to chunk metadata
2. Refactor GitIngestor to accept list of repositories
3. Update StateManager to track per-repo commit hashes
4. Create dedicated test suite in `tests/phase3_6/`

**Estimated Effort:** 1-2 days  
**Blockers:** None (Phase 3.5 complete)

### Future: Phase 3.7 - Document Intelligence

**Objective:** Extend RAG beyond code to include PDF documentation, API specs, and design docs.

**Scope:**
1. PDF parsing with layout preservation
2. API spec ingestion (OpenAPI/Swagger)
3. Markdown documentation chunking
4. Mixed content search (code + docs)

**Estimated Effort:** 2-3 days  
**Blockers:** Phase 3.6 completion

### Future: Phase 3.9 - Graph RAG

**Objective:** Cross-file relationship understanding (imports, function calls, class hierarchies).

**Scope:**
1. AST (Abstract Syntax Tree) parsing for Dart/Python
2. Build code graph (nodes = symbols, edges = references)
3. Graph-enhanced retrieval (traverse call chains)
4. Multi-hop reasoning ("What calls this function?")

**Estimated Effort:** 1-2 weeks  
**Blockers:** Phase 3.7 completion

---

## 📊 Verified Metrics (As of Phase 2.5)

### System Performance

| Metric | Value | Benchmark |
|--------|-------|-----------|
| Ingestion Speed | ~33 chunks/second | CPU-bound (M1/M2) |
| Embedding Latency | 0.8s per batch (32 chunks) | sentence-transformers |
| Vector Indexing | 0.08s per batch (100 points) | Qdrant local |
| File Filtering | 57% reduction | Skip build/deps |
| Dart Detection | 85%+ precision | 148/173 files |

### Real-World Test (camera-module-flutter)

- **Repository:** `https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter.git`
- **Files Processed:** 173 files
- **Dart Files:** 148 (85.5%)
- **Chunks Created:** 832
- **Embedding Time:** 20.8 seconds
- **Indexing Time:** 0.7 seconds
- **Total Time:** ~25 seconds
- **RAG Query Test:** ✅ PASSED (retrieved accurate context)

---

## 🔒 System Anchor Commitment

> **Declaration:** This document represents the **Single Source of Truth** for Memoria RAG Backend architecture, feature state, and constraints as of 2025-12-22.

**Usage:**
1. **Before refactoring:** Check Critical Constraints section
2. **Before adding features:** Update Feature Manifest
3. **Before deployment:** Verify environment matches Deployment Constraints
4. **In code reviews:** Reference this doc for architectural decisions

**Maintenance:**
- Update after each phase completion
- Version control this document (commit with feature PRs)
- Review quarterly for accuracy

**Enforcement:**
- Pre-commit hooks validate constraints
- CI/CD pipeline checks for violations
- Architecture decisions require documentation change PR

---

## 📝 Changelog

### Version 3.5.3 (2025-12-22) - Robust Local Git Intelligence

**Changes:**
- ✅ Refactored `LocalGitAnalyzer` to support First Run (since_hash=None)
- ✅ Integrated analyzer into `GitIngestor.process_incremental` with non-blocking error handling
- ✅ Injected rich git metadata (ticket_ids, commit_messages, intent_summary) into chunks
- ✅ Created integration test suite - ALL TESTS PASSED

**Files Modified:**
- `scripts/local_git_analyzer.py`, `app/services/git_ingestor.py`, `tests/verify_ingestor_integration.py`

### Version 3.5.2 (2025-12-22) - Local Git Intelligence Foundation

**Changes:**
- ✅ Implemented `LocalGitAnalyzer` with ticket extraction and commit analysis
- ✅ Audit score: 100/100
- ✅ Created verification scripts

### Version 3.5.1 (2025-12-22) - Multi-MR Context Analysis

**Changes:**
- ✅ Multi-MR Context Analyzer for per-file metadata
- ✅ GitLab API integration for MR fetching

### Version 3.0.0 (2025-12-21) - Incremental Ingestion Engine

**Changes:**
- ✅ Auto mode detection (Full/Incremental/Skip)
- ✅ Git diff processing with StateManager
- ✅ Vector deletion for modified/deleted files

### Version 2.5.1 (2025-12-22) - Security Hardening

**Changes:**
- ✅ Consolidated `.env.example` with comprehensive documentation
- ✅ Created `.gitignore` with secrets protection
- ✅ Removed `.env` from git tracking

### Version 2.5.0 (2025-12-22) - Enterprise GitLab Ingestion

See `phase25_journey.md` for detailed implementation timeline.

---

**System Anchor Established.**  
**Security Hardened.**  
**Phase 3.5 Local Git Intelligence: COMPLETE.**  
**Ready for Phase 3.6: Multi-Repo Infrastructure.**

---

*Document Owner: Lead Architect*  
*Last Verified: 2025-12-22*  
*Next Review: Phase 3.6 Completion*
