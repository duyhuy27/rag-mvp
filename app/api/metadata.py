"""
Metadata Endpoint Module.

Provides metadata endpoints for UI autocomplete and filtering.
"""

import logging
from typing import List

from fastapi import APIRouter, Depends, status

from app.core.neo4j_driver import Neo4jDriver, get_neo4j_driver
from app.core.exceptions import DatabaseError
from pydantic import BaseModel, Field

# Configure module logger
logger = logging.getLogger(__name__)

# Create router
router = APIRouter()


class ProjectTagsResponse(BaseModel):
    """
    Response model for project tags endpoint.
    
    Attributes:
        tags: List of unique project tag values.
    """
    
    tags: List[str] = Field(
        default_factory=list,
        description="List of unique project tags available in the system",
        json_schema_extra={"example": ["FlutterApp", "NativeSDK", "BackendAPI"]},
    )


@router.get(
    "/metadata/project-tags",
    response_model=ProjectTagsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get all project tags",
    description="Fetch all unique project tags from Neo4j for autocomplete and filtering.",
)
async def get_project_tags(
    neo4j_driver: Neo4jDriver = Depends(get_neo4j_driver),
) -> ProjectTagsResponse:
    """
    Fetch all unique project tags from Neo4j.
    
    This endpoint queries the File nodes in Neo4j to extract all distinct
    project_tag values. Used by the UI for @mentions autocomplete.
    
    Args:
        neo4j_driver: Neo4j driver dependency.
        
    Returns:
        ProjectTagsResponse with list of tags.
        
    Raises:
        DatabaseError: If Neo4j query fails.
    """
    logger.info("Fetching project tags from Neo4j...")
    
    try:
        # Query for distinct project tags
        query = """
        MATCH (f:File)
        WHERE f.project_tag IS NOT NULL
        RETURN DISTINCT f.project_tag as tag
        ORDER BY tag
        """
        
        result = await neo4j_driver.execute_query(query)
        
        # Extract tags from results
        tags = [record["tag"] for record in result if record.get("tag")]
        
        logger.info(f"Found {len(tags)} unique project tags")
        
        return ProjectTagsResponse(tags=tags)
        
    except Exception as e:
        logger.error(f"Failed to fetch project tags: {e}")
        raise DatabaseError(f"Failed to fetch project tags: {e}") from e
