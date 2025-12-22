"""
Git Ingestion Schemas Module.

Pydantic models for Git repository ingestion endpoint request/response validation.
"""

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, field_validator


class GitIngestRequest(BaseModel):
    """
    Request model for the /ingest/git endpoint.
    
    Attributes:
        repo_url: GitHub or GitLab repository URL.
        branch: The branch to clone (default: "main").
    """
    
    repo_url: str = Field(
        ...,
        description="Git repository URL (GitHub or GitLab)",
        examples=["https://github.com/user/flutter-app", "https://gitlab.com/user/project"],
    )
    branch: str = Field(
        default="main",
        description="The branch to clone",
        examples=["main", "develop", "feature/new-ui"],
    )
    clone_url: Optional[str] = Field(
        default=None,
        description="Optional authenticated clone URL with embedded token (for GitLab Enterprise)",
        examples=["https://oauth2:token@gitlab.company.com/team/project.git"],
    )
    context_description: Optional[str] = Field(
        default=None,
        description="High-level description of the repository's purpose/domain for RAG context",
        examples=["Mobile application for e-commerce", "Backend API for payment processing"],
    )
    file_context_map: Optional[Dict[str, str]] = Field(
        default=None,
        description="Phase 3.5.1: Per-file context mapping (file_path -> MR context string)",
        examples=[{"lib/login.dart": "MR!1: Feature Login | MR!3: Hotfix Auth"}],
    )
    
    @field_validator("repo_url")
    @classmethod
    def validate_repo_url(cls, v: str) -> str:
        """Validate that the URL looks like a Git repository (GitHub or GitLab)."""
        v = v.strip()
        
        # Check for common Git URL patterns (supports custom GitLab instances)
        valid_patterns = [
            "https://",
            "http://",
            "git@",
        ]
        
        if not any(v.startswith(prefix) for prefix in valid_patterns):
            raise ValueError(
                "Invalid Git URL. Must start with https://, http://, or git@"
            )
        
        # Additional check: should contain a domain and path
        if "://" in v:
            # HTTPS/HTTP URL
            if not ("/" in v.split("://")[1]):
                raise ValueError("Invalid Git URL. Missing repository path")
        elif v.startswith("git@"):
            # SSH URL
            if ":" not in v:
                raise ValueError("Invalid Git SSH URL. Expected format: git@host:user/repo")
        
        return v
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "repo_url": "https://github.com/user/flutter-app",
                    "branch": "main",
                    "context_description": "Flutter mobile app for team collaboration",
                }
            ]
        }
    }


class GitIngestResponse(BaseModel):
    """
    Response model for the /ingest/git endpoint.
    
    Returns immediately with task_id for tracking.
    Processing happens in background.
    
    Attributes:
        status: Current status of the ingestion task.
        task_id: Unique identifier for tracking the task.
        message: Human-readable status message.
        repo_name: Extracted repository name.
        branch: The branch being processed.
    """
    
    status: str = Field(
        ...,
        description="Status of the ingestion task",
        examples=["processing", "completed", "failed"],
    )
    task_id: str = Field(
        ...,
        description="Unique task identifier for tracking",
    )
    message: str = Field(
        ...,
        description="Human-readable status message",
    )
    repo_name: str = Field(
        ...,
        description="Extracted repository name",
    )
    branch: str = Field(
        ...,
        description="Branch being processed",
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "status": "processing",
                    "task_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
                    "message": "Repository ingestion started in background",
                    "repo_name": "flutter-app",
                    "branch": "main",
                }
            ]
        }
    }


class GitIngestStatusResponse(BaseModel):
    """
    Response model for checking ingestion task status.
    
    Attributes:
        task_id: The task identifier.
        status: Current status (processing, completed, failed).
        repo_name: Repository name.
        branch: Branch name.
        documents_processed: Number of documents indexed (if completed).
        error: Error message (if failed).
        stats: Processing statistics.
    """
    
    task_id: str = Field(
        ...,
        description="Task identifier",
    )
    status: str = Field(
        ...,
        description="Current task status",
    )
    repo_name: str = Field(
        ...,
        description="Repository name",
    )
    branch: str = Field(
        ...,
        description="Branch name",
    )
    documents_processed: Optional[int] = Field(
        default=None,
        description="Number of documents indexed",
    )
    message: Optional[str] = Field(
        default=None,
        description="Status message",
    )
    error: Optional[str] = Field(
        default=None,
        description="Error message if failed",
    )
    stats: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Processing statistics",
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "task_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
                    "status": "completed",
                    "repo_name": "flutter-app",
                    "branch": "main",
                    "documents_processed": 150,
                    "message": "Successfully ingested 150 chunks",
                    "stats": {
                        "files_processed": 45,
                        "files_skipped_size": 2,
                        "files_skipped_binary": 10,
                        "chunks_created": 150,
                    },
                }
            ]
        }
    }
