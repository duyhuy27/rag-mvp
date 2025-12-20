"""
Ingestion Endpoint Module.

Provides endpoints for adding documents to the knowledge base:
- POST /ingest: Direct document ingestion
- POST /ingest/git: GitHub repository ingestion (async)
"""

import logging
import uuid
from typing import List

from fastapi import APIRouter, BackgroundTasks, status

from app.api.deps import EmbeddingServiceDep, SettingsDep, VectorServiceDep
from app.core.exceptions import IngestionException
from app.schemas.git_ingest import GitIngestRequest, GitIngestResponse
from app.schemas.ingest import IngestRequest, IngestResponse
from app.services.git_ingestor import GitIngestor, run_git_ingestion

# Configure module logger
logger = logging.getLogger(__name__)

# Create router
router = APIRouter()


@router.post(
    "/ingest",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest documents",
    description="Add documents to the Team Brain knowledge base.",
)
async def ingest_documents(
    request: IngestRequest,
    vector_service: VectorServiceDep,
    embedding_service: EmbeddingServiceDep,
    settings: SettingsDep,
) -> IngestResponse:
    """
    Ingest documents into the vector store.

    This endpoint:
    1. Receives document chunks with metadata
    2. Generates embeddings (dense + sparse) using EmbeddingService
    3. Stores documents in Qdrant with hybrid vectors

    Args:
        request: The ingestion request containing documents.
        vector_service: The vector store service dependency.
        embedding_service: The embedding service dependency.
        settings: Application settings dependency.

    Returns:
        IngestResponse: Summary of the ingestion operation.

    Raises:
        IngestionException: If document ingestion fails.
    """
    logger.info(
        "Received ingestion request: %d documents from source '%s'",
        len(request.documents),
        request.source,
    )

    try:
        # Extract text content from documents
        texts: List[str] = [doc.content for doc in request.documents]

        # Generate embeddings (dense + sparse)
        logger.info("Generating embeddings for %d documents...", len(texts))
        embeddings = await embedding_service.embed_texts(texts)

        dense_vectors = embeddings["dense"]
        sparse_vectors = embeddings["sparse"]

        logger.info(
            "Generated %d dense and %d sparse embeddings",
            len(dense_vectors),
            len(sparse_vectors),
        )

        # Prepare document payloads with metadata
        documents_payload = []
        for i, doc in enumerate(request.documents):
            payload = {
                "content": doc.content,
                "source": doc.source or request.source,
                "file_path": doc.file_path,
                "chunk_id": doc.chunk_id if doc.chunk_id else i,
                "repo_name": doc.repo_name,
                "branch": doc.branch,
                "commit_hash": doc.commit_hash,
                "author": doc.author,
                **doc.metadata,
            }
            # Remove None values
            documents_payload.append(
                {k: v for k, v in payload.items() if v is not None}
            )

        # Store documents in Qdrant
        logger.info("Storing documents in Qdrant...")
        documents_processed = await vector_service.add_documents(
            documents=documents_payload,
            dense_vectors=dense_vectors,
            sparse_vectors=sparse_vectors,
        )

        logger.info(
            "Successfully ingested %d documents into collection '%s'",
            documents_processed,
            settings.collection_name,
        )

        return IngestResponse(
            success=True,
            message=f"Successfully ingested {documents_processed} documents",
            documents_processed=documents_processed,
            collection=settings.collection_name,
            source=request.source,
            batch_id=request.batch_id,
        )

    except Exception as e:
        logger.error("Ingestion failed: %s", str(e))
        raise IngestionException(
            message="Failed to ingest documents",
            details={"error": str(e), "document_count": len(request.documents)},
        ) from e


@router.post(
    "/ingest/git",
    response_model=GitIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest GitHub repository",
    description="Clone and ingest a GitHub repository into the knowledge base. Processing runs in background.",
)
async def ingest_git_repo(
    request: GitIngestRequest,
    background_tasks: BackgroundTasks,
) -> GitIngestResponse:
    """
    Ingest a GitHub repository into the vector store.
    
    This endpoint:
    1. Validates the repository URL
    2. Starts a background task for cloning and processing
    3. Returns immediately with a task_id for tracking
    
    The background task:
    - Clones the repository (shallow clone)
    - Removes .git folder
    - Processes all eligible code files
    - Applies language-aware chunking (mobile-first strategy)
    - Indexes chunks into Qdrant with metadata
    - Cleans up temporary files
    
    Args:
        request: The Git ingestion request with repo_url and branch.
        background_tasks: FastAPI BackgroundTasks for async processing.
    
    Returns:
        GitIngestResponse: Immediate response with task_id for tracking.
    """
    # Generate unique task ID for tracking
    task_id = str(uuid.uuid4())
    
    # Extract repo name for response
    repo_name = GitIngestor.extract_repo_name(request.repo_url)
    
    logger.info(
        "Starting Git ingestion task %s: %s (branch: %s)",
        task_id,
        request.repo_url,
        request.branch,
    )
    
    # Add background task for async processing
    # This allows the client to get an immediate response
    background_tasks.add_task(
        run_git_ingestion,
        repo_url=request.repo_url,
        branch=request.branch,
        task_id=task_id,
    )
    
    return GitIngestResponse(
        status="processing",
        task_id=task_id,
        message="Repository ingestion started in background",
        repo_name=repo_name,
        branch=request.branch,
    )
