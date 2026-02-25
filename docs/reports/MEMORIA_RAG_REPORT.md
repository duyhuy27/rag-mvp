# MEMORIA RAG: Advanced Agentic Code Intelligence System
> **Technical Analysis & Architectural Report**
> *Prepared for: System Review & Presentation*

---

## 1. Executive Summary

**Memoria RAG** is not just a chatbot; it is a **Multi-Agent Code Intelligence System** designed to solve the complexity of enterprise mobile development. By combining **Hybrid Retrieval-Augmented Generation (RAG)** with **Knowledge Graphs (GraphRAG)** and **Agentic Orchestration**, it bridges the gap between high-level logic (Dart/Flutter) and low-level implementation (Kotlin/Swift/Native), providing deep, context-aware code analysis and automated reviews.

---

## 2. Problem Statement (Context & Challenge)

Modern mobile development faces unique challenges that standard RAG systems fail to address:

1.  **The "Black Hole" of Method Channels:** In Flutter apps, logic jumps from Dart to Native code via string-based `MethodChannel` calls. Standard static analysis and RAG systems lose track here, treating them as dead ends.
2.  **Context Window Limitations:** Enterprise codebases are too large to feed entirely into an LLM. Developers need to retrieve *only* the relevant logic, not the entire file.
3.  **Retrieval Noise:** Standard RAG often retrieves irrelevant files (translations, assets, generated code) instead of business logic, leading to hallucinations.
4.  **Verification Gap:** LLMs can generate plausible-looking code that is architecturally invalid or doesn't match the specific Jira task requirements.

---

## 3. The Solution: Memoria RAG Architecture

Memoria RAG introduces a **Semantically Guided, Graph-Augmented Architecture** to solve these problems.

### 3.1. Core Philosophy
*   **"Logic First"**: Prioritizes business logic files over configuration/UI.
*   **"Structure Aware"**: Understands code as functions and classes, not just lines of text.
*   **"Graph Linked"**: Explicitly maps cross-platform dependencies that static analysis misses.

### 3.2. High-Level Architecture

```mermaid
graph TD
    User[User / Jira] --> Orchestrator[Agent Orchestrator (LangGraph)]
    
    subgraph "Ingestion Pipeline"
        Git[Git Service] --> AST[AST Chunker (Tree-sitter)]
        AST --> VectorDB[(Qdrant - Vector Store)]
        AST --> GraphDB[(Neo4j - Knowledge Graph)]
    end
    
    subgraph "The Brain (Services)"
        Orchestrator --> RagEngine[RAG Engine]
        Orchestrator --> GraphExp[Graph Explorer]
        RagEngine --> HybridSearch[Hybrid Search (Dense + Sparse)]
        GraphExp --> CrossTrace[Cross-Platform Tracing]
    end
    
    subgraph "Agents"
        Orchestrator --> Analyst[Analyst Agent]
        Orchestrator --> Validator[Requirement Validator]
        Orchestrator --> Quality[Code Quality Agent]
        Orchestrator --> Auditor[Audit Agent]
    end
```

---

## 4. Key Technologies & Models

The system is built on a cutting-edge "Best of Breed" stack:

| Component | Technology / Model | Role |
| :--- | :--- | :--- |
| **Orchestration** | **LangGraph** | Manages the multi-agent state machine and workflow. |
| **LLM** | **Grok (x-ai/grok-code-fast-1)** | Specialized code LLM for high-speed, accurate analysis. |
| **Embeddings** | **Voyage AI (voyage-code-3)** | Code-optimized dense embeddings (1024 dim). |
| **Reranking** | **Voyage Rerank (rerank-2.5)** | Re-orders retrieval results for maximum relevance. |
| **Vector DB** | **Qdrant** | Stores semantic vectors for similarity search. |
| **Graph DB** | **Neo4j** | Stores structural relationships (Calls, Inheritance, Bridges). |
| **Parsing** | **Tree-sitter** | AST-based parsing for 165+ languages (Dart, Kotlin, etc.). |
| **Framework** | **FastAPI + LangChain** | Core backend and chain management. |

---

## 5. Implementation Details: How It Works

### 5.1. Intelligent Ingestion (The Foundation)
Instead of slicing text blindly, Memoria uses **AST Chunking** (`app/services/ast_chunker.py`):
*   **Method-Level Chunks**: Code is split by Function/Class boundaries using `tree-sitter`.
*   **Semantic Bridges**: The `Neo4jIngestor` detects `MethodChannel` calls in Dart and links them to their corresponding Handlers in Kotlin/Swift, creating a **"BridgeKey"** node in the graph. This stitches the two worlds together.

### 5.2. Hybrid Retrieval (The Recall)
When a query comes in:
1.  **Dense Search (Voyage)**: Finds conceptually similar code (e.g., "WiFi logic").
2.  **Sparse Search (BM25)**: Finds exact keyword matches (e.g., specific variable names).
3.  **Graph Traversal**: The `GraphExplorer` agent queries Neo4j to find "Impact Paths" — if you touch code A, does it break the Native Bridge B?

### 5.3. Agentic Workflow (The Intelligence)
The system runs a **LangGraph State Machine** (`app/agents/orchestrator.py`) with specialized agents:

1.  **Analyst Agent**: Reads the Jira ticket to understand *intent*.
2.  **Diff Analyzer**: Parses the actual code changes.
3.  **Requirement Validator**: **CRITICAL STEP**. Compares "Intent" (Jira) vs "Reality" (Code). If the code doesn't match the task, it fails immediately.
4.  **Graph Validator**: Checks architectural rules (e.g., "Service layer cannot import UI widgets").
5.  **Reporter**: Synthesizes a human-readable report in Vietnamese (Inverted Pyramid style).

---

## 6. Effectiveness Analysis: Why It Works?

### 6.1. Accuracy via "Logic Boosting"
The system implements a valid filtering mechanism (`chunk_filter.py`) that:
*   **Identifies**: Distinguishes between Logic files (`.dart`, `.kt`) and Noise (`.arb`, `.json`, `.g.dart`).
*   **Boosts**: Increases the retrieval score of logic files by **15%**.
*   **Result**: The LLM context is filled with *working code*, not translation strings.

### 6.2. Solving the "Hallucination" Problem
By enforcing **Hard Constraints** in the System Prompt:
*   *"NEVER use localization files for logic sources"*
*   *"If information is missing, report a GAP, do not invent it."*
This makes the system reliable enough for enterprise code review.

### 6.3. True Cross-Platform Understanding
Most tools see a Flutter app as two separate projects (Dart + Native). Memoria sees it as **One Unified Graph**.
*   **Benefit**: You can ask "If I change this Dart method, which Kotlin handler needs updating?" and get an exact answer.

---

## 7. Conclusions

Memoria RAG represents a shift from "Passive Search" to **"Active Code Intelligence"**.

*   **It is Aware**: It knows what the Jira task is.
*   **It is Deep**: It understands AST and Cross-Platform Graphs.
*   **It is Agentic**: It doesn't just answer; it validates, reviews, and reports.

**Status**: Production-Ready MVP with validated "Retrieval Quality Improvements" and a robust Multi-Agent workflow.
