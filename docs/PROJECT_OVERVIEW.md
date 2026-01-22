# 🧠 Memoria RAG Backend

## Tổng quan

**Memoria RAG** là hệ thống Retrieval-Augmented Generation (RAG) enterprise-grade, được thiết kế để xây dựng "bộ não tập thể" cho team phát triển phần mềm.

### Tính năng chính

- **Hybrid Search**: Kết hợp Dense + Sparse embeddings (BM25) cho kết quả tìm kiếm chính xác nhất
- **Multi-Source Ingestion**: Hỗ trợ Git repos, Documentation (Excel, PDF, Markdown)
- **Project-Aware Context**: Semantic linking giữa code và docs qua Project Tag
- **Local Git Intelligence**: Trích xuất ticket IDs, commit messages từ git history
- **Incremental Sync**: Smart diff-based ingestion, chỉ xử lý files thay đổi

## Kiến trúc

```
memoria-rag-backend/
├── app/
│   ├── api/          # FastAPI endpoints (chat, ingest, projects)
│   ├── core/         # Config, logging, exceptions
│   ├── services/     # Business logic (GitIngestor, VectorStore, RAGEngine)
│   └── schemas/      # Pydantic models
├── scripts/          # CLI tools (multi_repo_ingest, reset_knowledge)
├── tests/            # Pytest suite (phase3_6, phase3_7)
└── data/             # projects.json, activity logs
```

## Core Services

### 1. GitIngestor (`app/services/git_ingestor.py`)

Xử lý ingestion code từ Git repositories:

- Clone repo (full hoặc shallow)
- Filter files (skip binaries, lock files, node_modules)
- Language-aware chunking (đặc biệt Dart/Flutter)
- Metadata enrichment (tickets, commits, project_tag)
- **Phase 3.7.3**: Auto-discover project_tag từ URL patterns

### 2. VectorStore (`app/services/vector_store.py`)

Interface với Qdrant vector database:

- Hybrid search với BM25 + Dense vectors
- Project-based filtering
- Batch upsert cho performance

### 3. ProjectService (`app/services/project_service.py`)

Quản lý Project Registry:

- CRUD operations cho projects
- Pattern matching để link repos → projects
- Multi-pattern support (1 project → nhiều repos)

### 4. RAGEngine (`app/services/rag_engine.py`)

Orchestrate toàn bộ RAG pipeline:

- Query preprocessing
- Context retrieval từ VectorStore
- LLM prompting với Ollama/OpenRouter
- Response formatting

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/chat` | POST | Chat với RAG context |
| `/ingest/git` | POST | Ingest Git repository |
| `/ingest/doc` | POST | Ingest document (Excel, PDF) |
| `/projects` | GET/POST | Manage projects |
| `/projects/{tag}` | GET/PATCH/DELETE | Project CRUD |

## Quick Start

### 1. Setup Environment

```bash
# Clone repo
git clone https://gitlab.com/rag8940751/memoria-rag-backend.git
cd memoria-rag-backend

# Create virtualenv
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your settings:
# - QDRANT_URL
# - OPENROUTER_API_KEY
# - GITLAB_TOKEN (for private repos)
```

### 3. Run Services

```bash
# Start Qdrant + API (Docker)
docker compose up -d

# Or run API locally
uvicorn app.main:app --reload
```

### 4. Ingest Your First Repo

```bash
# Via API
curl -X POST http://localhost:8000/ingest/git \
  -H "Content-Type: application/json" \
  -d '{"repo_url": "https://github.com/your/repo.git"}'

# Via CLI
python scripts/multi_repo_ingest.py
```

## Project Phases

| Phase | Status | Description |
|-------|--------|-------------|
| 3.5 | ✅ Complete | Local Git Intelligence (ticket extraction) |
| 3.6 | ✅ Complete | Multi-Repo Infrastructure |
| 3.7.1 | ✅ Complete | AI Infrastructure (Ollama, Docling) |
| 3.7.2 | ✅ Complete | Project Registry |
| **3.7.3** | ✅ Complete | Git Auto-Link (Multi-Pattern Support) |

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run specific phase
pytest tests/phase3_7/ -v

# Run with coverage
pytest --cov=app tests/
```

## Tech Stack

- **FastAPI**: Async web framework
- **Qdrant**: Vector database
- **sentence-transformers**: Dense embeddings
- **Qdrant/bm25**: Sparse embeddings
- **LangChain**: Text splitting
- **Ollama**: Local LLM inference
- **Docling**: Document parsing (PDF, Excel)

## License

MIT License - Copyright (c) 2024 VNPT Technology
