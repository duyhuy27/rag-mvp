"""
Chat Endpoint Module.

Provides the /chat endpoints for RAG-based question answering and
chat history retrieval for the Streamlit UI.
"""

import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, status

from app.api.deps import (
    EmbeddingServiceDep,
    RAGEngineDep,
    SettingsDep,
    VectorServiceDep,
)
from app.core.chat_history import chat_history_store
from app.core.exceptions import RAGEngineException
from app.core.neo4j_driver import Neo4jDriver, get_neo4j_driver
from app.services.graph_context_builder import GraphContextBuilder
from app.services.query_router import get_query_router
from app.services.answer_synthesizer import get_answer_synthesizer
from app.services.context_gap_detector import get_context_gap_detector
from app.schemas.chat import (
    ChatHistoryMessage,
    ChatHistoryResponse,
    ChatHistoryResetResponse,
    ChatRequest,
    ChatResponse,
    SourceDocument,
)
from typing import Annotated

from fastapi import Depends

# Configure module logger
logger = logging.getLogger(__name__)

# Create router
router = APIRouter()


def _select_final_results(
    filtered_results: List[Dict[str, Any]],
    flow_file_patterns: Dict[str, List[str]],
    flow_type: str | None,
    is_flow: bool,
    top_k: int,
) -> List[Dict[str, Any]]:
    """
    Select top_k results while ensuring each flow layer has representation.

    For flow queries, guarantees at least 1 chunk per layer defined in
    flow_file_patterns. Non-flow queries simply return filtered_results[:top_k].

    Args:
        filtered_results: All filtered chunks (may include gap-fill).
        flow_file_patterns: Layer name -> file path patterns.
        flow_type: Detected flow type or None.
        is_flow: Whether this is a flow query.
        top_k: Maximum number of results to return.

    Returns:
        List of selected results, at most top_k items.
    """
    if not is_flow or not flow_file_patterns or not flow_type:
        return filtered_results[:top_k]

    # Phase 1: Reserve slots for each layer (1 chunk per layer)
    reserved: List[Dict[str, Any]] = []
    reserved_ids: set = set()
    remaining: List[Dict[str, Any]] = []

    # For each layer, find the best chunk (highest score) matching its pattern
    for layer_name, patterns in flow_file_patterns.items():
        best_chunk = None
        best_score = -1.0
        for result in filtered_results:
            rid = str(result.get("id", ""))
            if rid in reserved_ids:
                continue
            payload = result.get("payload", {})
            fp = payload.get("file_path", "").lower()
            for pattern in patterns:
                if pattern.lower() in fp:
                    score = result.get("score", 0.0)
                    if score > best_score:
                        best_chunk = result
                        best_score = score
                    break

        if best_chunk:
            reserved.append(best_chunk)
            reserved_ids.add(str(best_chunk.get("id", "")))

    # Phase 2: Fill remaining slots with highest-score non-reserved chunks
    budget = top_k - len(reserved)
    for result in filtered_results:
        if budget <= 0:
            break
        rid = str(result.get("id", ""))
        if rid not in reserved_ids:
            remaining.append(result)
            reserved_ids.add(rid)
            budget -= 1

    # Combine: reserved (layer-representative) + remaining (by score)
    final = reserved + remaining
    logger.info(
        "select_final_results: %d reserved (layers), %d remaining, total=%d (top_k=%d)",
        len(reserved), len(remaining), len(final), top_k,
    )
    return final


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Chat with Team Brain",
    description="Send a question and receive an AI-generated response based on your team's knowledge base.",
)
async def chat(
    request: ChatRequest,
    rag_engine: RAGEngineDep,
    vector_service: VectorServiceDep,
    embedding_service: EmbeddingServiceDep,
    settings: SettingsDep,
    neo4j_driver: Annotated[Neo4jDriver, Depends(get_neo4j_driver)] = None,
) -> ChatResponse:
    """
    Process a chat request using the standard RAG pipeline.

    This endpoint:
    1. Generates query embeddings (dense + sparse)
    2. Performs hybrid search to find relevant documents
    3. Builds context from search results
    4. Generates a response using the configured LLM
    5. Appends the turn to persistent chat history (for demo replay)

    Args:
        request: The chat request containing the user's query.
        rag_engine: The RAG engine dependency.
        vector_service: The vector store service dependency.
        embedding_service: The embedding service dependency.
        settings: Application settings dependency.
        neo4j_driver: Optional Neo4j driver for graph context.

    Returns:
        ChatResponse: The AI-generated response with source references.

    Raises:
        RAGEngineException: If RAG pipeline fails.
    """
    logger.info("Received chat request: %s", request.query[:100])

    try:
        # =============================================================================
        # ROUTER: Decide best pipeline
        # =============================================================================
        query_router = get_query_router()
        routing = query_router.route(
            query=request.query,
            has_graph=neo4j_driver is not None,
        )

        if routing.pipeline == "deep_search":
            response = await deep_search(
                request=request,
                rag_engine=rag_engine,
                vector_service=vector_service,
                embedding_service=embedding_service,
                settings=settings,
                neo4j_driver=neo4j_driver,
            )
            if response.reasoning_trace is None:
                response.reasoning_trace = []
            response.reasoning_trace.insert(
                0, f"Router: pipeline=deep_search, reasons={'; '.join(routing.reasons)}"
            )
            return response

        # =============================================================================
        # PHASE 0: @MENTIONS PARSING
        # =============================================================================
        from app.services.mention_parser import get_mention_parser
        
        mention_parser = get_mention_parser()
        mentions, cleaned_query = mention_parser.parse_query(request.query)
        
        # Use cleaned query for processing (without @mentions)
        processing_query = cleaned_query if mentions else request.query
        
        logger.info(f"@Mentions detected: {mentions}, cleaned query: '{processing_query}'")
        
        # =============================================================================
        # PHASE 1: QUERY PROCESSING & EXPANSION
        # =============================================================================
        from app.services.query_processor import get_query_processor
        from app.services.chunk_filter import get_chunk_filter
        
        query_processor = get_query_processor()
        chunk_filter = get_chunk_filter()
        
        # Detect query domain and expand queries (using cleaned query)
        logger.debug("Analyzing query context...")
        domains = query_processor.detect_domain(processing_query)
        expanded_queries = query_processor.expand_query(processing_query, domains)
        should_filter_session = query_processor.should_filter_session_mgmt(processing_query, domains)
        
        # Flow-aware query expansion: detect cross-platform flow queries
        is_flow = query_processor.is_flow_query(processing_query)
        flow_feature = None
        flow_file_patterns = {}
        flow_type = None
        if is_flow:
            flow_feature = query_processor.detect_flow_feature(processing_query)
            flow_type = query_processor.detect_flow_type(processing_query)
            if flow_feature:
                # If flow_type not detected from keywords, try feature map
                if flow_type is None:
                    from app.services.query_processor import FEATURE_FLOW_TYPE_MAP
                    flow_type = FEATURE_FLOW_TYPE_MAP.get(flow_feature)
                flow_layer_queries = query_processor.get_flow_layer_queries(flow_feature, flow_type=flow_type)
                flow_file_patterns = query_processor.get_flow_file_patterns(flow_feature, flow_type=flow_type)
                # Merge layer queries into expanded queries
                expanded_queries.extend(flow_layer_queries)
                logger.info(
                    "Flow query detected: feature='%s', flow_type='%s', added %d layer queries",
                    flow_feature, flow_type, len(flow_layer_queries),
                )
        
        logger.info(
            "Query analysis: domains=%s, expanded_queries=%d, filter_session=%s, is_flow=%s, flow_type=%s",
            domains,
            len(expanded_queries),
            should_filter_session,
            is_flow,
            flow_type,
        )
        
        # Build filter conditions for @mentions
        filter_conditions = request.filter or {}
        if mentions:
            filter_conditions["project_tag"] = {"$in": mentions}
            logger.info(f"Applied @mentions filter: project_tag IN {mentions}")
        
        # =============================================================================
        # PHASE 1.5: FEEDBACK MEMORY QUERY (HIGH-PRIORITY KNOWLEDGE)
        # =============================================================================
        feedback_context = None
        feedback_results = []  # Initialize to avoid NameError in reasoning trace
        if mentions:  # Only query feedback if project is specified
            try:
                logger.debug("Querying feedback memory for verified corrections...")
                feedback_embeddings = await embedding_service.embed_query(processing_query)
                feedback_results = await vector_service.search_feedback(
                    dense_vector=feedback_embeddings["dense"],
                    sparse_vector=feedback_embeddings["sparse"],
                    project_tags=mentions,
                    limit=3,
                    score_threshold=0.8,  # High confidence only
                )
                
                if feedback_results:
                    logger.info(f"✅ Found {len(feedback_results)} verified corrections from feedback memory")
                    # Build feedback context from corrections
                    corrections = [r["payload"].get("correction", "") for r in feedback_results]
                    feedback_context = "\n\n".join(corrections)
            except Exception as e:
                logger.warning(f"Feedback memory query failed (non-blocking): {e}")
                feedback_results = []
        
        # =============================================================================
        # PHASE 2: MULTI-QUERY HYBRID SEARCH
        # =============================================================================
        logger.debug("Performing multi-query hybrid search...")
        all_results = []
        seen_ids = set()  # Deduplication
        
        # For flow queries, search with more expanded queries to cover all layers
        max_search_queries = 8 if is_flow else 3
        
        # Search with each expanded query
        for exp_query in expanded_queries[:max_search_queries]:
            logger.debug("Searching with query: %s", exp_query[:50])
            
            # Generate embeddings for this query
            query_embeddings = await embedding_service.embed_query(exp_query)
            dense_vector = query_embeddings["dense"]
            sparse_vector = query_embeddings["sparse"]
            
            # Perform hybrid search with @mentions filter
            search_results = await vector_service.hybrid_search(
                query=exp_query,
                dense_vector=dense_vector,
                sparse_vector=sparse_vector,
                limit=settings.retrieval_top_k,  # Get top_k per query
                filter_conditions=filter_conditions,
            )
            
            # Add to results (deduplicate by ID)
            for result in search_results:
                result_id = result.get("id")
                if result_id not in seen_ids:
                    all_results.append(result)
                    seen_ids.add(result_id)
        
        logger.info("Multi-query search found %d unique documents (max_queries=%d)", len(all_results), max_search_queries)
        
        # =============================================================================
        # PHASE 3: CHUNK FILTERING (Enhanced with File Type Filtering)
        # =============================================================================
        logger.debug("Filtering chunks based on domain context and file types...")
        filtered_results = chunk_filter.filter_chunks(
            chunks=all_results,
            domains=domains,
            should_filter_session=should_filter_session,
            enable_file_filtering=True,  # Filter out localization/asset files
            boost_logic_files=True,      # Boost logic-containing files (+15%)
        )
        
        logger.info("Filtered results: %d -> %d chunks", len(all_results), len(filtered_results))
        
        # =============================================================================
        # PHASE 3.5: GRAPH CONTEXT EXTRACTION (CRITICAL - Context Injection!)
        # =============================================================================
        # Debug logging disabled for production
        
        graph_context = {}
        if neo4j_driver:
            try:
                logger.info("🔍 Extracting Neo4j sub-graph for enhanced context...")
                graph_builder = GraphContextBuilder(neo4j_driver)
                
                # Build context chunks for entity extraction
                temp_chunks = [r.get("payload", {}).get("content", "") for r in filtered_results[:5]]
                
                # Extract project tags from retrieved chunks
                retrieved_project_tags = set()
                for result in filtered_results[:10]:
                    payload = result.get("payload", {})
                    if payload.get("project_tag"):
                        retrieved_project_tags.add(payload["project_tag"])
                
                # Use @mentions if provided, otherwise use tags from retrieved chunks
                graph_project_tags = mentions if mentions else list(retrieved_project_tags)
                logger.info(f"Graph context using project_tags: {graph_project_tags}")
                
                # Extract relevant sub-graph
                graph_context = await graph_builder.extract_subgraph(
                    query=processing_query,
                    vector_chunks=temp_chunks,
                    project_tags=graph_project_tags if graph_project_tags else None,
                )
                
                # Debug logging disabled
                
                if graph_context.get("has_graph_data"):
                    logger.info("✅ Graph context extracted: %s", graph_context["graph_summary"])
                else:
                    logger.debug("No graph data found for this query")
                    
            except Exception as e:
                # Debug logging disabled
                logger.warning(f"Graph context extraction failed (non-blocking): {e}")
        else:
            # Debug logging disabled
            graph_context = {}
        
        # =============================================================================
        # PHASE 3.6: FLOW GAP-FILL (Ensure all cross-platform layers are present)
        # =============================================================================
        if is_flow and flow_feature:
            try:
                from app.services.flow_gap_filler import ensure_flow_layers_in_results
                
                # Get graph-driven required file paths
                graph_required_files = graph_context.get("required_flow_file_paths", [])
                
                # Use project tags from @mentions only.
                # Do NOT imply tags from chunks, as cross-platform flow spans projects.
                # Inference from initial chunks is dangerous if they only cover one side (e.g. Flutter).
                gap_fill_tags = mentions if mentions else None
                
                pre_gap_count = len(filtered_results)
                filtered_results = await ensure_flow_layers_in_results(
                    vector_service=vector_service,
                    flow_file_patterns=flow_file_patterns,
                    current_results=filtered_results,
                    project_tags=gap_fill_tags,
                    chunks_per_layer=8,
                    required_file_paths=graph_required_files,
                )
                gap_filled = len(filtered_results) - pre_gap_count
                
                if gap_filled > 0:
                    logger.info(
                        "✅ Flow gap-fill: added %d chunks (total: %d)",
                        gap_filled, len(filtered_results),
                    )
            except Exception as e:
                logger.warning(f"Flow gap-fill failed (non-blocking): {e}")
        
        # =============================================================================
        # PHASE 4: CONTEXT BUILDING & ANSWER GENERATION (Enhanced with Graph)
        # =============================================================================
        logger.debug("Building context from filtered chunks...")
        context_chunks: List[str] = []
        source_documents: List[SourceDocument] = []

        # Take top K after filtering (flow-type-aware selection)
        top_k = request.top_k or settings.retrieval_top_k
        final_results = _select_final_results(
            filtered_results=filtered_results,
            flow_file_patterns=flow_file_patterns,
            flow_type=flow_type,
            is_flow=is_flow,
            top_k=top_k,
        )
        
        # OPTIMIZATION: Whole-File Retrieval for high-relevance chunks
        # If top chunk has score > 0.7, fetch entire file for better context
        seen_files = set()
        
        for result in final_results:
            payload = result.get("payload", {})
            content = payload.get("content", "")
            
            if content:
                file_path = payload.get("file_path", "unknown")
                score = result.get("score", 0.0)
                
                # WHOLE-FILE RETRIEVAL: For high-confidence matches (score > 0.65)
                # and reasonably-sized files, include entire file content
                if score > 0.65 and file_path not in seen_files:
                    # Query for all chunks from this file
                    try:
                        file_chunks = await vector_service.search(
                            query_text="",  # Empty query - just filter by file
                            filter_conditions={
                                "must": [{"key": "file_path", "match": {"value": file_path}}]
                            },
                            limit=100,  # Increased from 50 to handle larger SDK files
                            vector_name=None  # Skip vector search, use filter only
                        )
                        
                        # Check if file is reasonable size (< 80 chunks ~ 160KB)
                        # Increased from 30 to allow larger SDK files like OHCameraSdkPlugin.kt
                        if file_chunks and len(file_chunks) <= 80:
                            seen_files.add(file_path)
                            # Combine all chunks from this file
                            full_file_content = "\n".join([
                                c.get("payload", {}).get("content", "")
                                for c in file_chunks
                            ])
                            metadata_context = f"\n### 📄 FULL FILE CONTEXT (High Relevance): {file_path}\n"
                            context_chunks.append(metadata_context + full_file_content)
                            logger.info(f"✅ Whole-file retrieval: {file_path} ({len(file_chunks)} chunks)")
                            continue  # Skip single chunk, we already added full file
                        
                        # Fallback for oversized files (> 80 chunks): take top 20 most relevant
                        elif file_chunks and len(file_chunks) > 80:
                            seen_files.add(file_path)
                            sorted_chunks = sorted(
                                file_chunks,
                                key=lambda x: x.get("score", 0.0),
                                reverse=True,
                            )[:20]
                            
                            partial_content = "\n".join([
                                c.get("payload", {}).get("content", "")
                                for c in sorted_chunks
                            ])
                            metadata_context = f"\n### 📄 PARTIAL FILE CONTEXT (Top 20 chunks): {file_path}\n"
                            context_chunks.append(metadata_context + partial_content)
                            logger.info(
                                f"✅ Partial-file retrieval: {file_path} "
                                f"(top 20/{len(file_chunks)} chunks)"
                            )
                            continue
                            
                    except Exception as e:
                        logger.warning(f"Whole-file retrieval failed for {file_path}: {e}")
                
                # Standard single-chunk context
                metadata_context = f"\n### FILE: {file_path}\n"
                context_chunks.append(metadata_context + content)
                
                # Build source document for response
                source_doc = SourceDocument(
                    content=content[:800],  # Truncate for response (demo: more preview)
                    source=payload.get("source", "manual"),
                    file_path=file_path,
                    score=score,
                    metadata={
                        k: v for k, v in payload.items()
                        if k not in ["content", "source", "file_path"]
                    },
                )
                source_documents.append(source_doc)

        # CRITICAL: Inject VERIFIED HUMAN KNOWLEDGE first (highest priority)
        if feedback_context:
            feedback_text = f"""
## 🔒 VERIFIED HUMAN KNOWLEDGE (HIGHEST PRIORITY)

{feedback_context}

---
IMPORTANT: The above corrections were verified by human experts. Use this knowledge first.
"""
            context_chunks.insert(0, feedback_text)
            logger.info("✅ Feedback context injected into LLM prompt (HIGHEST PRIORITY)")

        # CRITICAL: Enhance context with Neo4j graph data
        if graph_context.get("has_graph_data"):
            # NEW: Enhanced context with Semantic Signals
            graph_context_text = f"""

## 🧠 SEMANTIC CODE ARCHITECTURE (from Neo4j Graph):

### Signal Nodes (Semantic Anchors):
{graph_context.get('semantic_signals', 'No semantic signals found')}

### Cross-Platform Relationships:
{graph_context['cross_platform_traces']}

### Related Methods:
{graph_context['related_methods']}

### Analysis Summary:
{graph_context.get('graph_summary', '')}

---
📌 **How to use this context:**
- Signal Nodes represent key concepts (e.g., CONNECT, PTZ_CONTROL) that bridge different code layers
- Use signals to understand semantic flow without line-by-line tracing
- Related methods show the ecosystem around each signal
- Prioritize signal-based reasoning over traditional traces when available
"""
            # Insert after feedback (if exists) or at beginning
            insert_pos = 1 if feedback_context else 0
            context_chunks.insert(insert_pos, graph_context_text)
            
            # Debug logging disabled
            
            logger.info("✅ Enhanced graph context (with Semantic Signals) injected into LLM prompt")
        else:
            # No graph data available
            pass

        # =============================================================================
        # PHASE 3.8: CONTEXT GAP DETECTION (Clarification)
        # =============================================================================
        gap_detector = get_context_gap_detector()
        gaps = gap_detector.detect_gaps(
            query=request.query,
            context_chunks=final_results,
            graph_context=graph_context,
        )
        if gaps.get("has_gaps"):
            clarification_text = "Cần bổ sung thêm context để trả lời chính xác:\n"
            clarification_text += "\n".join(
                [f"- {q}" for q in gaps.get("clarification_questions", [])]
            )
            return ChatResponse(
                answer=clarification_text,
                sources=source_documents,
                model=rag_engine.settings.llm_model or "anthropic/claude-3-haiku",
                reasoning_trace=[
                    "Context gap detected - clarification required",
                    f"Gaps: {', '.join(gaps.get('gap_types', []))}",
                ],
                graph_context=None,
                needs_clarification=True,
                clarification_questions=gaps.get("clarification_questions", []),
                context_gaps=gaps,
            )

        # Step 4: Generate answer using RAG engine (now with graph context + flow type!)
        logger.debug("Generating answer with %d context chunks (flow_type=%s)...", len(context_chunks), flow_type)
        answer = await rag_engine.generate_answer(
            query=request.query,
            context_chunks=context_chunks,
            flow_type_hint=flow_type,
        )
        synthesizer = get_answer_synthesizer()
        answer = synthesizer.synthesize(answer=answer)

        # Get model name for response
        model = rag_engine.settings.llm_model or "anthropic/claude-3-haiku"

        logger.info("Successfully generated response for query")

        # Build reasoning trace for transparency
        reasoning_trace = [
            f"Router: pipeline=standard, reasons={'; '.join(routing.reasons)}",
            f"@Mentions detected: {mentions if mentions else 'None'}",
            f"Domains detected: {', '.join(domains) if domains else 'None'}",
            f"Flow query: {'Yes (feature=' + str(flow_feature) + ', type=' + str(flow_type) + ')' if is_flow else 'No'}",
            f"Query expanded to {len(expanded_queries)} variations (max_search={8 if is_flow else 3})",
            f"Multi-query search found {len(all_results)} total chunks",
            f"Filtered to {len(filtered_results)} relevant chunks",
            f"Final context chunks: {len(final_results)}",
            f"Graph context: {'Yes (' + str(graph_context.get('signal_count', 0)) + ' signals, ' + str(graph_context.get('trace_count', 0)) + ' traces)' if graph_context.get('has_graph_data') else 'No'}",
            f"Flow gap-fill: {'Yes (' + str(len(graph_context.get('required_flow_file_paths', []))) + ' graph files)' if is_flow else 'N/A'}",
            f"Feedback used: {'Yes (' + str(len(feedback_results)) + ' corrections)' if feedback_context else 'No'}",
        ]

        # Format graph context as string for response
        graph_context_str = None
        if graph_context.get("has_graph_data"):
            summary = graph_context.get("graph_summary", "")
            traces = graph_context.get("cross_platform_traces", [])
            if isinstance(traces, list):
                bridge_list = "\n".join([f"• {t}" for t in traces[:15]])
                graph_context_str = f"{summary}\n\nBridges:\n{bridge_list}"
            else:
                graph_context_str = summary
        
        viz_queries = graph_context.get("visualization_queries") or []

        response = ChatResponse(
            answer=answer,
            sources=source_documents,
            model=model,
            reasoning_trace=reasoning_trace,
            graph_context=graph_context_str,
            needs_clarification=False,
            clarification_questions=None,
            context_gaps=gaps,
            visualization_queries=viz_queries if viz_queries else None,
        )
        # Persist turn in chat history (standard / fast mode)
        try:
            chat_history_store.append_turn(
                user_message=request.query,
                assistant_message=response.answer,
                is_deep=False,
                sources=[doc.model_dump() for doc in response.sources],
                reasoning_trace=response.reasoning_trace or [],
                graph_context=response.graph_context,
                visualization_queries=response.visualization_queries,
            )
        except Exception as e:  # noqa: BLE001
            # Non-blocking: failure to persist history must not break chat
            logger.warning("Failed to append chat history: %s", e)

        return response

    except RAGEngineException:
        raise
    except Exception as e:
        logger.error("Chat request failed: %s", str(e))
        raise RAGEngineException(
            message="Failed to process chat request",
            details={"query": request.query[:100], "error": str(e)},
        ) from e


@router.post(
    "/chat/deep-search",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Deep Search with Multi-Agent Workflow",
    description=(
        "Advanced search using multi-agent workflow with auto-discovery of related methods. "
        "Use this for complex queries that require comprehensive flow explanations or "
        "cross-platform tracing."
    ),
)
async def deep_search(
    request: ChatRequest,
    rag_engine: RAGEngineDep,
    vector_service: VectorServiceDep,
    embedding_service: EmbeddingServiceDep,
    settings: SettingsDep,
    neo4j_driver: Annotated[Neo4jDriver, Depends(get_neo4j_driver)] = None,
) -> ChatResponse:
    """
    Deep search with multi-agent workflow (LangGraph).
    
    Use this for complex queries that require:
    - Auto-discovery of related methods
    - Cross-platform tracing
    - Comprehensive flow explanations
    
    The agent automatically:
    1. Analyzes query type
    2. Performs initial retrieval
    3. Extracts entities (methods/classes) from results
    4. Expands search to related methods (parallel)
    5. Synthesizes comprehensive answer
    
    Args:
        request: Chat request with query and optional filters.
        rag_engine: RAG engine for answer generation.
        vector_service: Vector store service.
        embedding_service: Embedding service.
        settings: Application settings.
        neo4j_driver: Optional Neo4j driver for graph context.
    
    Returns:
        ChatResponse with answer, sources, and metadata.
    
    Raises:
        RAGEngineException: If search or generation fails.
    """
    try:
        logger.info("Deep search request: query=%s", request.query[:50])
        
        # Parse @mentions from query
        import re
        mentions = re.findall(r"@(\w+)", request.query)
        cleaned_query = re.sub(r"@\w+", "", request.query).strip()
        
        # Create deep search agent
        from app.agents.deep_search_agent import DeepSearchAgent
        from app.services.code_parser import CodeParser
        
        agent = DeepSearchAgent(
            vector_service=vector_service,
            embedding_service=embedding_service,
            code_parser=CodeParser(),
            timeout_per_node=10.0,
            max_expansion_methods=10,
        )
        
        # Run workflow
        result = await agent.run(
            query=cleaned_query,
            project_tags=mentions or None,
            limit=settings.retrieval_top_k,
        )
        
        # Extract chunks and format as source documents
        all_chunks = result["all_chunks"]
        source_documents = []
        
        for chunk in all_chunks:
            payload = chunk.get("payload", {})
            source_documents.append(
                SourceDocument(
                    content=payload.get("content", ""),
                    file_path=payload.get("file_path", ""),
                    repo_name=payload.get("repo_name", ""),
                    branch=payload.get("branch", ""),
                    score=chunk.get("rerank_score", chunk.get("score", 0.0)),
                    metadata={
                        "language": payload.get("language"),
                        "chunk_type": payload.get("chunk_type"),
                        "function_name": payload.get("function_name"),
                        "line_start": payload.get("line_start"),
                        "line_end": payload.get("line_end"),
                    },
                )
            )
        
        # Apply adaptive context loading
        from app.services.adaptive_context import AdaptiveContextLoader
        
        context_loader = AdaptiveContextLoader(
            repo_base_path=settings.temp_repos_dir if hasattr(settings, 'temp_repos_dir') else "/tmp/repos",
            file_size_threshold=2500,  # INCREASED from 500 to 2500 to handle larger files
            score_threshold=0.45,  # LOWERED to 0.45 for better recall (rerank_score typically lower)
        )
        
        enhanced_chunks = await context_loader.load_context(
            search_results=all_chunks,
            query=cleaned_query,
        )
        
        # Extract context for LLM
        context_chunks = [c["payload"]["content"] for c in enhanced_chunks]
        
        # =============================================================================
        # PHASE 3.5: GRAPH CONTEXT EXTRACTION (CRITICAL FIX for Issue 3.1)
        # =============================================================================
        graph_context = {}
        if neo4j_driver:
            try:
                logger.info("🔍 Extracting Neo4j sub-graph for deep-search enhanced context...")
                graph_builder = GraphContextBuilder(neo4j_driver)
                
                # Build context chunks for entity extraction
                temp_chunks = [c["payload"]["content"] for c in enhanced_chunks[:5]]
                
                # Extract project tags from retrieved chunks
                retrieved_project_tags = set()
                for chunk in enhanced_chunks[:10]:
                    payload = chunk.get("payload", {})
                    if payload.get("project_tag"):
                        retrieved_project_tags.add(payload["project_tag"])
                
                # Use @mentions if provided, otherwise use tags from retrieved chunks
                graph_project_tags = mentions if mentions else list(retrieved_project_tags)
                logger.info(f"Graph context using project_tags: {graph_project_tags}")
                
                # Extract relevant sub-graph
                graph_context = await graph_builder.extract_subgraph(
                    query=cleaned_query,
                    vector_chunks=temp_chunks,
                    project_tags=graph_project_tags if graph_project_tags else None,
                )
                
                if graph_context.get("has_graph_data"):
                    logger.info("✅ Graph context extracted: %s", graph_context["graph_summary"])
                    
                    # Inject graph context into LLM prompt
                    graph_context_text = f"""

## 🧠 SEMANTIC CODE ARCHITECTURE (from Neo4j Graph):

### Signal Nodes (Semantic Anchors):
{graph_context.get('semantic_signals', 'No semantic signals found')}

### Cross-Platform Relationships:
{graph_context['cross_platform_traces']}

### Related Methods:
{graph_context['related_methods']}

### Analysis Summary:
{graph_context.get('graph_summary', '')}

---
📌 **How to use this context:**
- Signal Nodes represent key concepts (e.g., CONNECT, PTZ_CONTROL) that bridge different code layers
- Use signals to understand semantic flow without line-by-line tracing
- Related methods show the ecosystem around each signal
- Prioritize signal-based reasoning over traditional traces when available
"""
                    context_chunks.insert(0, graph_context_text)
                    logger.info("✅ Enhanced graph context (with Semantic Signals) injected into deep-search LLM prompt")
                else:
                    logger.debug("No graph data found for this deep-search query")
                    
            except Exception as e:
                logger.warning(f"Graph context extraction failed (non-blocking): {e}")
        else:
            graph_context = {}
        
        # =============================================================================
        # PHASE 3.6: FLOW GAP-FILL for deep_search (same as standard pipeline)
        # =============================================================================
        from app.services.query_processor import get_query_processor as _get_qp, FEATURE_FLOW_TYPE_MAP
        _qp = _get_qp()
        is_flow_deep = _qp.is_flow_query(cleaned_query)
        flow_feature_deep = None
        flow_type_deep = None
        gap_filled_deep = 0
        
        if is_flow_deep:
            flow_feature_deep = _qp.detect_flow_feature(cleaned_query)
            flow_type_deep = _qp.detect_flow_type(cleaned_query)
            if flow_feature_deep:
                if flow_type_deep is None:
                    flow_type_deep = FEATURE_FLOW_TYPE_MAP.get(flow_feature_deep)
                try:
                    from app.services.flow_gap_filler import ensure_flow_layers_in_results
                    
                    flow_file_patterns_deep = _qp.get_flow_file_patterns(flow_feature_deep, flow_type=flow_type_deep)
                    graph_required_files = graph_context.get("required_flow_file_paths", [])
                    
                    # Use project tags from @mentions only.
                    # Do NOT imply tags from chunks, as cross-platform flow spans projects.
                    gap_fill_tags = mentions if mentions else None
                    
                    pre_count = len(enhanced_chunks)
                    enhanced_chunks = await ensure_flow_layers_in_results(
                        vector_service=vector_service,
                        flow_file_patterns=flow_file_patterns_deep,
                        current_results=enhanced_chunks,
                        project_tags=gap_fill_tags,
                        chunks_per_layer=8,
                        required_file_paths=graph_required_files,
                    )
                    gap_filled_deep = len(enhanced_chunks) - pre_count
                    
                    if gap_filled_deep > 0:
                        # Re-extract context with gap-filled chunks
                        context_chunks = [c["payload"]["content"] for c in enhanced_chunks]
                        # Re-build source documents with gap-filled chunks
                        for chunk in enhanced_chunks[pre_count:]:
                            payload = chunk.get("payload", {})
                            source_documents.append(
                                SourceDocument(
                                    content=payload.get("content", ""),
                                    file_path=payload.get("file_path", ""),
                                    repo_name=payload.get("repo_name", ""),
                                    branch=payload.get("branch", ""),
                                    score=chunk.get("score", 0.5),
                                    metadata={
                                        "language": payload.get("language"),
                                        "chunk_type": payload.get("chunk_type"),
                                        "function_name": payload.get("function_name"),
                                        "line_start": payload.get("line_start"),
                                        "line_end": payload.get("line_end"),
                                    },
                                )
                            )
                        logger.info(
                            "✅ Deep-search flow gap-fill: added %d chunks (total: %d)",
                            gap_filled_deep, len(enhanced_chunks),
                        )
                except Exception as e:
                    logger.warning(f"Deep-search flow gap-fill failed (non-blocking): {e}")
        
        # Generate answer using RAG engine (now with graph context!)
        gap_detector = get_context_gap_detector()
        gaps = gap_detector.detect_gaps(
            query=cleaned_query,
            context_chunks=enhanced_chunks,
            graph_context=graph_context,
        )
        if gaps.get("has_gaps"):
            clarification_text = "Cần bổ sung thêm context để trả lời chính xác:\n"
            clarification_text += "\n".join(
                [f"- {q}" for q in gaps.get("clarification_questions", [])]
            )
            return ChatResponse(
                answer=clarification_text,
                sources=source_documents,
                model=rag_engine.settings.llm_model or "anthropic/claude-3-haiku",
                reasoning_trace=[
                    "Context gap detected - clarification required",
                    f"Gaps: {', '.join(gaps.get('gap_types', []))}",
                ],
                graph_context=None,
                needs_clarification=True,
                clarification_questions=gaps.get("clarification_questions", []),
                context_gaps=gaps,
            )

        answer = await rag_engine.generate_answer(
            query=cleaned_query,
            context_chunks=context_chunks,
            flow_type_hint=flow_type_deep if is_flow_deep else None,
        )
        synthesizer = get_answer_synthesizer()
        answer = synthesizer.synthesize(answer=answer)
        
        # Get model name
        model = rag_engine.settings.llm_model or "anthropic/claude-3-haiku"
        
        logger.info("Deep search completed successfully")
        
        # Build reasoning trace (ENHANCED with Graph RAG info + Agent trace)
        reasoning_trace = [
            "=== Multi-Agent Workflow Execution ===",
        ]
        
        # Add agent's internal reasoning trace (from LangGraph nodes)
        agent_trace = result.get("reasoning_trace", [])
        if agent_trace:
            reasoning_trace.extend(agent_trace)
            reasoning_trace.append("=== Post-Processing ===")
        
        # Add post-processing steps
        reasoning_trace.extend([
            f"@Mentions detected: {mentions if mentions else 'None'}",
            f"Adaptive context: {sum(1 for c in enhanced_chunks if c.get('payload', {}).get('context_mode') == 'full_file')} full files loaded",
            f"Graph RAG: {'Yes (' + str(graph_context.get('signal_count', 0)) + ' signals, ' + str(graph_context.get('trace_count', 0)) + ' traces)' if graph_context.get('has_graph_data') else 'No graph data'}",
            f"Flow query: {'Yes (feature=' + str(flow_feature_deep) + ', type=' + str(flow_type_deep) + ', gap-filled=' + str(gap_filled_deep) + ')' if is_flow_deep else 'No'}",
            f"Final context chunks: {len(context_chunks)}",
        ])
        
        if result.get("error"):
            reasoning_trace.append(f"⚠️ Warning: {result['error']}")
        
        # Format graph context as string for response
        graph_context_str = None
        if graph_context.get("has_graph_data"):
            summary = graph_context.get("graph_summary", "")
            traces = graph_context.get("cross_platform_traces", [])
            if isinstance(traces, list):
                bridge_list = "\n".join([f"• {t}" for t in traces[:15]])
                graph_context_str = f"{summary}\n\nBridges:\n{bridge_list}"
            else:
                graph_context_str = summary

        viz_queries_deep = graph_context.get("visualization_queries") or []
        
        response = ChatResponse(
            answer=answer,
            sources=source_documents,
            model=model,
            reasoning_trace=reasoning_trace,
            graph_context=graph_context_str,
            needs_clarification=False,
            clarification_questions=None,
            context_gaps=gaps,
            visualization_queries=viz_queries_deep if viz_queries_deep else None,
        )
        
        # Persist turn in chat history (deep-search mode)
        try:
            chat_history_store.append_turn(
                user_message=request.query,
                assistant_message=response.answer,
                is_deep=True,
                sources=[doc.model_dump() for doc in response.sources],
                reasoning_trace=response.reasoning_trace or [],
                graph_context=response.graph_context,
                visualization_queries=response.visualization_queries,
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("Failed to append deep-search chat history: %s", e)
        
        return response
    
    except RAGEngineException:
        raise
    except Exception as e:
        logger.error("Deep search request failed: %s", str(e))
        raise RAGEngineException(
            message="Failed to process deep search request",
            details={"query": request.query[:100], "error": str(e)},
        ) from e


@router.get(
    "/chat/history",
    response_model=ChatHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get persistent chat history",
    description=(
        "Return the persisted chat history used by the Streamlit UI so that "
        "conversations can be reloaded after restart. Intended primarily for demo use."
    ),
)
async def get_chat_history() -> ChatHistoryResponse:
    """
    Get the full persistent chat history.

    Returns:
        ChatHistoryResponse containing ordered messages.
    """
    messages_raw = chat_history_store.get_history()
    # Validate/normalize via Pydantic model to ensure schema correctness
    messages = [ChatHistoryMessage(**msg) for msg in messages_raw]
    return ChatHistoryResponse(messages=messages)


@router.delete(
    "/chat/history",
    response_model=ChatHistoryResetResponse,
    status_code=status.HTTP_200_OK,
    summary="Clear chat history",
    description="Reset persistent chat history. Use to start a new conversation.",
)
async def delete_chat_history() -> ChatHistoryResetResponse:
    """
    Clear all persistent chat history.

    Returns:
        ChatHistoryResetResponse with confirmation message.
    """
    chat_history_store.reset()
    return ChatHistoryResetResponse(message="Chat history cleared.")
