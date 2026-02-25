# MEMORIA RAG: Presentation Outline (Slide Deck)

## Slide 1: Title Slide
- **Title**: Memoria RAG - Advanced Agentic Code Intelligence System
- **Subtitle**: Transforming Mobile Development with Hybrid RAG & Graph Knowledge
- **Team**: [Your Name/Team Name]

## Slide 2: The Mobile Development Challenge
- **Problem**: Complexity of Cross-Platform Apps (Flutter + Native).
- **The Gap**: "Black Hole" of Method Channels - tools lose track code jumping from Dart to Kotlin/Swift.
- **The Noise**: Standard RAG retrieves irrelevant files (translations, assets) instead of logic.
- **The Scale**: Enterprise codebases are too massive for simple context windows.

## Slide 3: The Solution - Memoria RAG
- **Core Strategy**: **Hybrid RAG + Knowledge Graph + Multi-Agent Orchestration**.
- **Philosophy**:
    - **Logic First**: Prioritize business logic over UI text.
    - **Structure Aware**: Understand code as Functions/Classes, not just text.
    - **Graph Linked**: Map dependencies across languages.

## Slide 4: High-Level Architecture
- **Diagram**: [Ingestion] -> [Analysis] -> [Orchestration] -> [Agents]
- **Key Components**:
    - **Deep Ingestion**: Smart AST parsing (Tree-sitter).
    - **Knowledge Graph**: Neo4j tracking cross-platform links.
    - **Agent Orchestrator**: LangGraph managing specialized AI agents.

## Slide 5: The "Brain" - Key Technologies
- **Orchestration**: **LangGraph** (State Machine for Review Process).
- **LLM**: **Grok (x-ai/grok-code-fast-1)** - Optimized for code understanding.
- **Embeddings**: **Voyage AI (1024 dim)** - Semantic code search.
- **Databases**:
    - **Qdrant**: Vector Search (Concept similarity).
    - **Neo4j**: Graph Search (Structural dependencies).

## Slide 6: How Ingestion Works (The Foundation)
- **AST Chunking**: Splits code intelligently by Function/Class boundaries.
- **Semantic Bridges**: Automatically detects `MethodChannel` calls.
- **Graph Nodes**: Creates "BridgeKey" nodes linking Dart Callers to Native Handlers.
- **Code Filter**: Boosts logic files (+15% score) to reduce hallucination.

## Slide 7: The "Agentic" Workflow
- **Roles**:
    1. **Analyst**: Understands Jira intent.
    2. **Validator**: Checks if code matches Jira requirements (Pass/Fail).
    3. **Graph Explorer**: Traces impact paths across platforms.
    4. **Reporter**: Generates comprehensive, actionable feedback.

## Slide 8: Why It's Effective?
- **Accuracy**: Logic Boosting ensures relevant context retrieval.
- **Reliability**: Hard Constraints prevent hallucination ("Don't make up code").
- **Depth**: True cross-platform understanding (Dart <-> Kotlin).
- **Actionable**: Provides specific line numbers and architectural feedback.

## Slide 9: Conclusion & Impact
- **Shift**: From "Passive Search" to **"Active Code Intelligence"**.
- **Result**: Faster reviews, safer refactors, and better documentation.
- **Status**: Production-Ready MVP with validated quality improvements.

## Slide 10: Q&A
- **Discussion Points**: Implementation details, future roadmap (Phase 4).
