# PROJECT_STATE.md

**Last Updated:** 2025-12-22  
**Version:** 2.5.1  
**Status:** Phase 2.5 Security Hardening → Ready for Phase 3

---

## 🎯 Project Identity

**Name:** Memoria RAG Backend (Team Brain)  
**Organization:** VNPT Technology  
**Purpose:** Enterprise-Grade RAG System for Hybrid Mobile Architecture

**Goal:**  
Provide intelligent code search and knowledge retrieval across multiple Flutter/Dart mobile applications in a corporate GitLab environment, with VPN/proxy support and context-aware semantic understanding.

**Current Phase:** Phase 2.5 (Enterprise GitLab Ingestion) - ✅ COMPLETED  
**Next Phase:** Phase 3 (Incremental Engine - Git Diff Processing)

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

### 🔄 Phase 3: Incremental Engine (PLANNED)

#### Feature: Git Diff Processing
- **Status:** 🔵 NOT STARTED
- **Priority:** HIGH
- **Scope:**
  - Detect changed files via `git diff`
  - Reprocess only modified files
  - Update existing vectors (not full re-ingest)
  - Preserve unchanged chunks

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

### Immediate Next: Phase 3 - Incremental Engine

**Objective:** Reduce re-ingestion cost for frequently updated repositories.

**Scope:**
1. Implement Git diff detection
2. Identify changed files only
3. Update vectors for modified chunks
4. Preserve unchanged chunks (reduce embedding cost)

**Estimated Effort:** 2-3 days  
**Blockers:** None (Phase 2.5 complete)

### Future: Phase 4 - Graph RAG

**Objective:** Cross-file relationship understanding (imports, function calls, class hierarchies).

**Scope:**
1. AST (Abstract Syntax Tree) parsing for Dart/Python
2. Build code graph (nodes = symbols, edges = references)
3. Graph-enhanced retrieval (traverse call chains)
4. Multi-hop reasoning ("What calls this function?")

**Estimated Effort:** 1-2 weeks  
**Blockers:** Phase 3 completion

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

### Version 2.5.1 (2025-12-22) - Security Hardening

**Changes:**
- ✅ Consolidated `.env.example` with comprehensive documentation (127 lines)
- ✅ Created `.gitignore` with critical secrets protection
- ✅ Removed `.env` from git tracking (`git rm --cached`)
- ✅ Added Security & Configuration Management constraints (SC-1 to SC-3)
- ⚠️ **Action Required:** All developers must rotate credentials if previously exposed

**Files Modified:**
- `/Users/huangan/SpaceX/rag/memoria-rag-mvp_001/.env.example` (Rewritten)
- `/Users/huangan/SpaceX/rag/memoria-rag-mvp_001/.gitignore` (Created)
- `/Users/huangan/SpaceX/rag/memoria-rag-mvp_001/PROJECT_STATE.md` (Updated)

### Version 2.5.0 (2025-12-22) - Enterprise GitLab Ingestion

See `phase25_journey.md` for detailed implementation timeline.

---

**System Anchor Established.**  
**Security Hardened.**  
**Ready for Phase 3: Incremental Engine.**

---

*Document Owner: Lead Architect*  
*Last Verified: 2025-12-22*  
*Next Review: Phase 3 Completion*
