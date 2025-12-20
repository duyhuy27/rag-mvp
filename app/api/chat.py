"""
Chat Endpoint Module.

Provides the /chat endpoint for RAG-based question answering.
"""

import logging
from typing import Any, Dict, List

from fastapi import APIRouter, status

from app.api.deps import (
    EmbeddingServiceDep,
    RAGEngineDep,
    SettingsDep,
    VectorServiceDep,
)
from app.core.exceptions import RAGEngineException
from app.schemas.chat import ChatRequest, ChatResponse, SourceDocument

# Configure module logger
logger = logging.getLogger(__name__)

# Create router
router = APIRouter()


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
) -> ChatResponse:
    """
    Process a chat request using RAG pipeline.

    This endpoint:
    1. Generates query embeddings (dense + sparse)
    2. Performs hybrid search to find relevant documents
    3. Builds context from search results
    4. Generates a response using the configured LLM

    Args:
        request: The chat request containing the user's query.
        rag_engine: The RAG engine dependency.
        vector_service: The vector store service dependency.
        embedding_service: The embedding service dependency.
        settings: Application settings dependency.

    Returns:
        ChatResponse: The AI-generated response with source references.

    Raises:
        RAGEngineException: If RAG pipeline fails.
    """
    logger.info("Received chat request: %s", request.query[:100])

    try:
        # Step 1: Generate query embeddings (dense + sparse)
        logger.debug("Generating query embeddings...")
        query_embeddings = await embedding_service.embed_query(request.query)

        dense_vector = query_embeddings["dense"]
        sparse_vector = query_embeddings["sparse"]

        # Step 2: Perform hybrid search
        logger.debug("Performing hybrid search...")
        top_k = request.top_k or settings.retrieval_top_k
        
        search_results = await vector_service.hybrid_search(
            dense_vector=dense_vector,
            sparse_vector=sparse_vector,
            limit=top_k,
            filter_conditions=request.filter,
        )

        logger.info("Found %d relevant documents", len(search_results))

        # Step 3: Build context from search results
        context_chunks: List[str] = []
        source_documents: List[SourceDocument] = []

        for result in search_results:
            payload = result.get("payload", {})
            content = payload.get("content", "")
            
            if content:
                context_chunks.append(content)
                
                # Build source document for response
                source_doc = SourceDocument(
                    content=content[:500],  # Truncate for response
                    source=payload.get("source", "manual"),
                    file_path=payload.get("file_path"),
                    score=result.get("score", 0.0),
                    metadata={
                        k: v for k, v in payload.items()
                        if k not in ["content", "source", "file_path"]
                    },
                )
                source_documents.append(source_doc)

        # Step 4: Generate answer using RAG engine
        logger.debug("Generating answer with %d context chunks...", len(context_chunks))
        answer = await rag_engine.generate_answer(
            query=request.query,
            context_chunks=context_chunks,
        )

        # Get model name for response
        model = rag_engine.settings.llm_model
        if not model or model == "anthropic/claude-3-haiku":
            model = "google/gemini-2.0-flash-exp:free"

        logger.info("Successfully generated response for query")

        return ChatResponse(
            answer=answer,
            sources=source_documents,
            model=model,
        )

    except RAGEngineException:
        raise
    except Exception as e:
        logger.error("Chat request failed: %s", str(e))
        raise RAGEngineException(
            message="Failed to process chat request",
            details={"query": request.query[:100], "error": str(e)},
        ) from e
