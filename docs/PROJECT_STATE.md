# 🧠 Memoria RAG - Project State

## 📍 Current Status
**Phase:** 4.0 - Production Ready (MVP Consolidated)
**Last Updated:** 2026-01-22
**Stability:** Stable

---

## 🚀 Key Achievements
1.  **Multi-Repo Knowledge Graph:** 
    - Ingest thành công code từ nhiều repo Git (Flutter App, SDK, Shared Libs) với authentication Token.
    - Hỗ trợ "Cross-link Intelligence" (Bridge Intelligence): Tự động liên kết code Dart với Native (Kotlin/Swift).
2.  **High-Performance Ingestion:**
    - Git Clone optimization (Shallow clone).
    - Authentication injection cho Private Repos (GitLab Enterprise).
3.  **Modern UI (Streamlit):**
    - Giao diện "Grok-style" Minimalist.
    - Tích hợp Git Project Selector (Auto-fetch projects từ GitLab Group).
    - PIN Access Protection cho Ingestion panel.
4.  **Consolidated Architecture:**
    - Cấu trúc thư mục chuẩn (`app/`, `docs/`, `tests/`).
    - Config tập trung (`.env`, `config.py`).

---

## 📂 Architecture Overview

### Core Components
-   **Backend:** FastAPI (`app/main.py`) running on port 8000.
-   **Vector DB:** Qdrant (Docker) storing code embeddings.
-   **LLM Engine:** Grok/OpenRouter integration via `RAGEngine`.
-   **Frontend:** Streamlit (`ui_app.py`) running on port 8501.

### Key Logic Flows
-   **Ingestion:** `GitIngestor` -> Clone -> Language-aware Chunking (Dart/Kotlin/Swift) -> Vector Embeddings.
-   **Retrieval:** Semantic Search + Bridge Pattern Matching -> LLM Generation.

---

## 🛠 Usage Guide

### 1. Start System
```bash
docker compose up -d
streamlit run ui_app.py
```

### 2. Ingest Data
- Access UI: http://localhost:8501
- Sidebar -> PIN (Default: 272727) -> GitLab Selector.
- Select Group -> Fetch Projects -> **Start Ingestion**.

### 3. Ask Questions
- Chat interface supports context-aware queries.
- Example: *"Logic thanh toán OneRetailX hoạt động thế nào?"*

---

## 🗓 Roadmap (Next Steps)
- [ ] **Phase 4.1: Documentation Auto-Gen:** Tự động gen docs từ code đã ingest.
- [ ] **Phase 4.2: CI/CD Pipeline:** Tự động ingest khi có push lên GitLab branch develop.

