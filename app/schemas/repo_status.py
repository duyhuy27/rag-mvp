"""
Repository Status Schemas Module.

Pydantic models for tracking repository synchronization status.
Used by Remote Sensor to detect updates without cloning repos.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict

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


# ==================================
# Phase 3.5 Enhancement: MR Details
# ==================================


class CommitInfo(BaseModel):
    """Information about a single commit."""

    sha: str = Field(..., description="Short commit SHA (12 chars)")
    message: str = Field(..., description="Commit message/title")
    author: str = Field(..., description="Commit author name")
    date: str = Field(..., description="Commit date (ISO format)")


class FileChange(BaseModel):
    """Details of a single file change."""

    path: str = Field(..., description="File path")
    status: str = Field(..., description="NEW, MODIFIED, DELETED, RENAMED")
    insertions: int = Field(default=0, description="Lines added")
    deletions: int = Field(default=0, description="Lines removed")


class MRInfo(BaseModel):
    """Merge Request information."""

    iid: int = Field(..., description="MR number (internal ID)")
    title: str = Field(..., description="MR title")
    author: str = Field(..., description="MR author username")
    state: str = Field(..., description="opened, closed, merged")
    web_url: str = Field(..., description="GitLab MR URL")


class UpdateDetails(BaseModel):
    """
    Detailed information about pending update.
    
    Fetched from GitLab API to show user what will be ingested.
    """

    commits: List[CommitInfo] = Field(
        default_factory=list,
        description="List of commits in the update",
    )
    files: List[FileChange] = Field(
        default_factory=list,
        description="List of changed files (max 20)",
    )
    mr_info: Optional[MRInfo] = Field(
        None,
        description="Related MR if found",
    )
    stats: Dict[str, int] = Field(
        default_factory=dict,
        description="Overall stats (insertions, deletions, total_files)",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "commits": [
                        {
                            "sha": "7f85ff0fd2d4",
                            "message": "test: Phase 3.5 sensor detection",
                            "author": "huangan",
                            "date": "2025-12-22T10:37:00+07:00",
                        }
                    ],
                    "files": [
                        {
                            "path": "SENSOR_TEST.md",
                            "status": "NEW",
                            "insertions": 22,
                            "deletions": 0,
                        }
                    ],
                    "mr_info": {
                        "iid": 3,
                        "title": "feat: Phase 3.5 - Smart CLI Dashboard",
                        "author": "huangan",
                        "state": "merged",
                        "web_url": "https://gitlab.com/...",
                    },
                    "stats": {
                        "insertions": 22,
                        "deletions": 0,
                        "total_files": 1,
                    },
                }
            ]
        }
    }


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
