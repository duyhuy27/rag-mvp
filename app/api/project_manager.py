"""
Project Manager API - Project Registry CRUD and Pattern Matching.

Provides endpoints for project management and auto-discovery testing.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.project_service import ProjectMetadata, ProjectService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


# === Request/Response Schemas ===


class CreateProjectRequest(BaseModel):
    """Request schema for creating a new project."""

    tag: str = Field(
        ...,
        description="Unique slug identifier (a-z0-9_)",
        examples=["smarthome_v2"],
    )
    name: str = Field(
        ..., description="Human-readable name", examples=["Smart Home v2.0"]
    )
    description: str = Field(
        ...,
        description="High-level context for AI reasoning",
        examples=["IoT camera system with AI analytics"],
    )
    match_patterns: Optional[dict[str, list[str]]] = Field(
        default=None,
        description="Auto-discovery rules per system",
        examples=[{"git": ["vnpt/cam-ai"], "jira": ["SH"]}],
    )


class PatternLookupRequest(BaseModel):
    """Request schema for testing pattern matching."""

    system: str = Field(
        ...,
        description="Source system identifier",
        examples=["git", "jira", "doc"],
    )
    value: str = Field(
        ...,
        description="Value to match against patterns",
        examples=["https://github.com/vnpt/cam-ai", "SH-1234"],
    )


class ProjectListResponse(BaseModel):
    """Response schema for listing projects."""

    projects: List[ProjectMetadata]
    count: int


# === Endpoints ===


@router.get("", response_model=ProjectListResponse)
async def list_projects() -> ProjectListResponse:
    """
    List all registered projects.
    
    Returns:
        ProjectListResponse with all projects and count
    """
    service = ProjectService()
    projects = service.list_projects()

    logger.info("Listed %d projects", len(projects))
    return ProjectListResponse(projects=projects, count=len(projects))


@router.post("", response_model=ProjectMetadata, status_code=201)
async def create_project(request: CreateProjectRequest) -> ProjectMetadata:
    """
    Create a new project with validation.
    
    Args:
        request: Project creation payload
        
    Returns:
        Created ProjectMetadata
        
    Raises:
        HTTPException 400: Invalid tag format or duplicate tag
        HTTPException 500: Internal server error
    """
    service = ProjectService()

    try:
        project = service.create_project(
            tag=request.tag,
            name=request.name,
            description=request.description,
            match_patterns=request.match_patterns,
        )
        logger.info("Created project: %s", request.tag)
        return project

    except ValueError as e:
        logger.warning("Validation error creating project: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Failed to create project: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/lookup", response_model=Optional[ProjectMetadata])
async def lookup_project(request: PatternLookupRequest) -> Optional[ProjectMetadata]:
    """
    Test pattern matching logic - find project by system and value.
    
    Helper endpoint to verify auto-discovery rules are working correctly.
    
    Args:
        request: System name and value to match
        
    Returns:
        Matching ProjectMetadata or None
        
    Examples:
        POST /api/v1/projects/lookup
        {
            "system": "git",
            "value": "https://github.com/vnpt/cam-ai"
        }
    """
    service = ProjectService()
    project = service.find_project_by_pattern(
        system=request.system, value=request.value
    )

    if project:
        logger.info(
            "Pattern lookup matched project '%s' for %s:%s",
            project.tag,
            request.system,
            request.value,
        )
    else:
        logger.debug(
            "No project matched for %s:%s", request.system, request.value
        )

    return project
