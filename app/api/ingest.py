"""
Ingestion Endpoint Module.

Provides endpoints for adding documents to the knowledge base:
- POST /ingest: Direct document ingestion
- POST /ingest/git: GitHub repository ingestion (async)
- GET /ingest/status/{task_id}: Check ingestion task status
"""

import logging
import uuid
from typing import List

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.api.deps import EmbeddingServiceDep, GitLabServiceDep, SettingsDep, VectorServiceDep
from app.core.exceptions import IngestionException
from app.core.task_manager import get_task_manager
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
    
    # Create task in TaskManager (Phase 3.8.1)
    task_manager = get_task_manager()
    task_manager.create_task(
        task_id=task_id,
        message="Queued for ingestion...",
    )
    
    # Add background task for async processing
    # This allows the client to get an immediate response
    background_tasks.add_task(
        run_git_ingestion,
        repo_url=request.repo_url,
        branch=request.branch,
        task_id=task_id,
        clone_url=request.clone_url,  # NEW: GitLab authenticated URL
        context_description=request.context_description,  # NEW: Context metadata
        file_context_map=request.file_context_map,  # Phase 3.5.1: Per-file context
        local_path=request.local_path,  # NEW: Local directory ingestion
    )
    
    return GitIngestResponse(
        status="processing",
        task_id=task_id,
        message="Repository ingestion started in background",
        repo_name=repo_name,
        branch=request.branch,
    )


@router.get(
    "/ingest/status/{task_id}",
    summary="Check ingestion task status",
    description="Get the status and progress of a background ingestion task.",
)
async def get_ingest_status(task_id: str):
    """
    Check the status of a background ingestion task.
    
    Args:
        task_id: The task ID returned from /ingest/git.
    
    Returns:
        Task status including progress, percentage, and any errors.
    
    Raises:
        HTTPException: If task not found.
    """
    task_manager = get_task_manager()
    task = task_manager.get_task(task_id)
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task not found: {task_id}",
        )
    
    return task.to_dict()


@router.get(
    "/gitlab/groups/{group_id}/projects",
    summary="List GitLab group projects",
    description="Fetch all projects from a GitLab group for batch ingestion.",
)
async def list_gitlab_group_projects(
    group_id: int,
    gitlab_service: GitLabServiceDep,
):
    """
    List all projects in a GitLab group.
    
    This endpoint is used by the CLI tool to browse available projects
    before triggering batch ingestion.
    
    Args:
        group_id: GitLab group ID.
        gitlab_service: GitLab service dependency.
    
    Returns:
        List of project dictionaries with metadata.
    
    Raises:
        VectorStoreException: If GitLab API call fails.
    """
    logger.info("Fetching projects for GitLab group %d", group_id)
    
    projects = await gitlab_service.get_group_projects(group_id)
    
    logger.info("Found %d projects in group %d", len(projects), group_id)
    
    return {
        "group_id": group_id,
        "project_count": len(projects),
        "projects": projects,
    }
