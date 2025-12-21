"""
State Management Schemas Module.

Pydantic models for ingestion state tracking across repositories.
Supports incremental ingestion by tracking last commit hash per repo.
"""

from datetime import datetime
from typing import Dict

from pydantic import BaseModel, Field


class RepoState(BaseModel):
    """
    State of a single repository ingestion.
    
    Tracks the last successful ingestion commit and metadata
    to enable incremental updates.
    
    Attributes:
        last_commit_hash: Git commit SHA of last successful ingestion.
        last_updated_at: UTC timestamp of last ingestion completion.
        repo_url: Original repository URL (for reference).
        branch: Branch name that was ingested.
        total_chunks: Total number of chunks indexed for this repo.
        ingestion_mode: Mode used in last ingestion (full/incremental/skipped).
    """
    
    last_commit_hash: str = Field(
        ...,
        description="Git commit hash of last successful ingestion",
        min_length=7,
        max_length=40,
    )
    last_updated_at: datetime = Field(
        ...,
        description="Timestamp of last ingestion completion (UTC)",
    )
    repo_url: str = Field(
        ...,
        description="Original repository URL",
    )
    branch: str = Field(
        ...,
        description="Branch name",
    )
    total_chunks: int = Field(
        default=0,
        ge=0,
        description="Total number of chunks indexed",
    )
    ingestion_mode: str = Field(
        default="full",
        description="Last ingestion mode: full | incremental | skipped",
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "last_commit_hash": "a1b2c3d4e5f67890abcdef1234567890abcdef12",
                    "last_updated_at": "2025-12-22T01:00:00Z",
                    "repo_url": "https://gitlab.vnpt-technology.vn/mobile/camera-flutter.git",
                    "branch": "develop",
                    "total_chunks": 832,
                    "ingestion_mode": "full",
                }
            ]
        }
    }


class IngestionStateFile(BaseModel):
    """
    Root structure for ingestion state file.
    
    Stores state for all repositories in a single JSON file.
    The repo_key is formatted as: {repo_url}_{branch}
    
    Attributes:
        version: Schema version for future migrations.
        repos: Map of repo_key to RepoState.
    """
    
    version: str = Field(
        default="1.0",
        description="State file schema version",
    )
    repos: Dict[str, RepoState] = Field(
        default_factory=dict,
        description="Map of repo_key (url_branch) to repository state",
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "version": "1.0",
                    "repos": {
                        "https://gitlab.com/user/repo.git_main": {
                            "last_commit_hash": "abc123",
                            "last_updated_at": "2025-12-22T01:00:00Z",
                            "repo_url": "https://gitlab.com/user/repo.git",
                            "branch": "main",
                            "total_chunks": 150,
                            "ingestion_mode": "incremental",
                        }
                    },
                }
            ]
        }
    }
