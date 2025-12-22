"""
Activity Log Schemas Module.

Pydantic models for audit trail logging of all ingestion activities.
Used by ActivityLogger to ensure structured, validated log entries.
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class ActivityAction(str, Enum):
    """Types of actions that can be logged."""
    
    INGEST_FULL = "INGEST_FULL"
    INGEST_INCREMENTAL = "INGEST_INCREMENTAL"
    INGEST_SKIPPED = "INGEST_SKIPPED"
    CHECK_UPDATE = "CHECK_UPDATE"
    ERROR = "ERROR"


class ActivityStatus(str, Enum):
    """Status of the action."""
    
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"


class ActivityLog(BaseModel):
    """
    Single activity log entry.
    
    Represents one logged action in the audit trail.
    Stored as JSON Lines (JSONL) format in activity_log.jsonl.
    
    Attributes:
        timestamp: ISO8601 timestamp when action occurred.
        action: Type of action performed.
        repo_name: Repository name (extracted from URL).
        branch: Branch name.
        status: Outcome of the action.
        details: Human-readable details (e.g., "Added 832 chunks").
        duration_ms: Duration in milliseconds.
    """
    
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="UTC timestamp of action",
    )
    action: ActivityAction = Field(
        ...,
        description="Type of action performed",
    )
    repo_name: str = Field(
        ...,
        description="Repository name",
        min_length=1,
    )
    branch: str = Field(
        ...,
        description="Branch name",
        min_length=1,
    )
    status: ActivityStatus = Field(
        ...,
        description="Action outcome",
    )
    details: str = Field(
        default="",
        description="Additional details about the action",
    )
    duration_ms: int = Field(
        default=0,
        ge=0,
        description="Duration in milliseconds",
    )
    
    @field_validator("timestamp", mode="before")
    @classmethod
    def ensure_utc(cls, v):
        """Ensure timestamp is in UTC."""
        if isinstance(v, datetime):
            return v
        if isinstance(v, str):
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        return v
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "timestamp": "2025-12-22T10:00:00Z",
                    "action": "INGEST_FULL",
                    "repo_name": "memoria-rag-backend",
                    "branch": "develop",
                    "status": "SUCCESS",
                    "details": "Added 832 chunks",
                    "duration_ms": 25400,
                }
            ]
        }
    }
