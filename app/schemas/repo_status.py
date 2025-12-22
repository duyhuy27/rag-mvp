"""
Repository Status Schemas Module.

Pydantic models for tracking repository synchronization status.
Used by Remote Sensor to detect updates without cloning repos.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class RepoStatus(str, Enum):
    """Repository synchronization status."""
    
    UPDATE = "🔴 UPDATE"    # Remote commit != Local commit (needs sync)
    SYNCED = "✅ SYNCED"    # Remote commit == Local commit (up to date)
    NEW = "⚪ NEW"          # No local state (never ingested)
    ERROR = "⚠️ ERROR"      # Failed to check remote (network/auth issue)


class RepoInfo(BaseModel):
    """
    Basic repository information.
    
    Used as input for remote status checking.
    
    Attributes:
        repo_url: Full repository URL (HTTPS or SSH).
        branch: Branch name to check.
        repo_name: Display name (extracted from URL).
    """
    
    repo_url: str = Field(
        ...,
        description="Repository URL",
        min_length=1,
    )
    branch: str = Field(
        ...,
        description="Branch name",
        min_length=1,
    )
    repo_name: str = Field(
        ...,
        description="Repository display name",
        min_length=1,
    )


class RepoStatusResult(BaseModel):
    """
    Repository status check result.
    
    Combines repo info with status and commit hashes.
    Used by CLI dashboard to display sync status.
    
    Attributes:
        repo_info: Repository information.
        status: Current synchronization status.
        remote_commit: Remote commit hash (if available).
        local_commit: Local commit hash from state (if available).
        error_message: Error details if status is ERROR.
    """
    
    repo_info: RepoInfo = Field(
        ...,
        description="Repository information",
    )
    status: RepoStatus = Field(
        ...,
        description="Synchronization status",
    )
    remote_commit: Optional[str] = Field(
        default=None,
        description="Remote commit hash (40 chars)",
        min_length=7,
        max_length=40,
    )
    local_commit: Optional[str] = Field(
        default=None,
        description="Local commit hash from state",
        min_length=7,
        max_length=40,
    )
    error_message: Optional[str] = Field(
        default=None,
        description="Error details if status is ERROR",
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "repo_info": {
                        "repo_url": "https://gitlab.com/user/repo.git",
                        "branch": "main",
                        "repo_name": "repo",
                    },
                    "status": "UPDATE",
                    "remote_commit": "abc123def456",
                    "local_commit": "xyz789",
                    "error_message": None,
                }
            ]
        }
    }
