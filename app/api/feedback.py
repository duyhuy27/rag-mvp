"""
Feedback Endpoint Module.

Provides the /chat/feedback endpoint for storing human corrections.
"""

import hashlib
import logging
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, status

from app.api.deps import EmbeddingServiceDep, VectorServiceDep
from app.core.exceptions import VectorStoreException
from app.schemas.feedback import FeedbackRequest, FeedbackResponse

# Configure module logger
logger = logging.getLogger(__name__)

# Create router
router = APIRouter()


def generate_feedback_id(query: str, project_tag: str) -> str:
    """
    Generate a unique feedback ID based on query and project_tag.
    
    Args:
        query: User query.
        project_tag: Project identifier.
        
    Returns:
        Unique feedback ID prefixed with 'fb_'.
    """
    content = f"{query}_{project_tag}_{datetime.utcnow().isoformat()}"
    hash_digest = hashlib.sha256(content.encode()).hexdigest()
    return f"fb_{hash_digest[:16]}"


@router.post(
    "/chat/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit human correction",
    description="Store human-verified corrections as high-priority knowledge for future queries.",
)
async def submit_feedback(
    request: FeedbackRequest,
    vector_service: VectorServiceDep,
    embedding_service: EmbeddingServiceDep,
) -> FeedbackResponse:
    """
    Store human correction as high-priority knowledge.
    
    This endpoint embeds the correction and stores it in the user_experience_memory
    collection with high priority metadata. Future queries will retrieve these
    corrections and inject them as "VERIFIED HUMAN KNOWLEDGE" into the LLM prompt.
    
    Args:
        request: Feedback request containing query, correction, and project_tag.
        vector_service: Vector store service for storage.
        embedding_service: Embedding service for vectorization.
        
    Returns:
        FeedbackResponse with confirmation.
        
    Raises:
        VectorStoreException: If feedback storage fails.
    """
    logger.info(
        f"Received feedback submission: query='{request.query[:50]}...', project_tag={request.project_tag}"
    )
    
    try:
        # Generate unique feedback ID
        feedback_id = generate_feedback_id(request.query, request.project_tag)
        
        # Embed the correction (we want to match similar queries to this correction)
        logger.debug("Generating embeddings for correction...")
        embeddings = await embedding_service.embed_query(request.correction)
        
        # Prepare feedback document for storage
        feedback_doc = {
            "id": feedback_id,
            "content": request.correction,  # The correction is the content to retrieve
            "dense_vector": embeddings["dense"],
            "sparse_vector": embeddings["sparse"],
            "metadata": {
                "original_query": request.query,
                "correction": request.correction,
                "project_tag": request.project_tag,
                "timestamp": datetime.utcnow().isoformat(),
                "priority": 1.0,  # High priority for retrieval boosting
                "source": "human_feedback",
            },
        }
        
        # Store in user_experience_memory collection
        logger.debug(f"Storing feedback in user_experience_memory collection...")
        await vector_service.add_feedback_document(feedback_doc)
        
        logger.info(f"✅ Feedback stored successfully: {feedback_id}")
        
        return FeedbackResponse(
            feedback_id=feedback_id,
            message="Feedback stored successfully. Team Brain will learn from this.",
            project_tag=request.project_tag,
        )
        
    except VectorStoreException:
        raise
    except Exception as e:
        logger.error(f"Feedback submission failed: {e}")
        raise VectorStoreException(
            message="Failed to store feedback",
            details={"query": request.query[:100], "error": str(e)},
        ) from e
