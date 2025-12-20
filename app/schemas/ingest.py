"""
Ingestion Schemas Module.

Pydantic models for document ingestion endpoint request/response validation.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DocumentChunk(BaseModel):
    """
    Represents a document chunk for ingestion.

    Follows the RAG Engineering Standards metadata schema.

    Attributes:
        content: The text content of the document chunk.
        source: The origin type (e.g., "github", "confluence", "manual").
        repo_name: Name of the Git repository (if applicable).
        branch: The specific branch of the repository (if applicable).
        file_path: The full path to the source file.
        commit_hash: The Git commit SHA (if applicable).
        author: The author of the content or commit.
        chunk_id: A unique identifier for the chunk within its parent document.
        metadata: Additional custom metadata.
    """

    content: str = Field(
        ...,
        min_length=1,
        description="The text content of the document chunk",
    )
    source: str = Field(
        default="manual",
        pattern=r"^(github|confluence|notion|manual|other)$",
        description="The origin type of the document",
    )
    repo_name: Optional[str] = Field(
        default=None,
        description="Name of the Git repository",
    )
    branch: Optional[str] = Field(
        default=None,
        description="The specific branch of the repository",
    )
    file_path: str = Field(
        ...,
        description="The full path to the source file",
    )
    commit_hash: Optional[str] = Field(
        default=None,
        pattern=r"^[a-f0-9]{40}$",
        description="The Git commit SHA (40 character hex string)",
    )
    author: Optional[str] = Field(
        default=None,
        description="The author of the content or commit",
    )
    chunk_id: int = Field(
        default=0,
        ge=0,
        description="A unique identifier for the chunk within its parent document",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional custom metadata",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "content": "def hello_world():\n    print('Hello, World!')",
                    "source": "github",
                    "repo_name": "team-brain",
                    "branch": "main",
                    "file_path": "src/utils/greetings.py",
                    "commit_hash": "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0",
                    "author": "developer@example.com",
                    "chunk_id": 0,
                    "metadata": {"language": "python"},
                }
            ]
        }
    }


class IngestRequest(BaseModel):
    """
    Request model for the /ingest endpoint.

    Attributes:
        documents: List of document chunks to ingest.
        source: The default source for all documents.
        batch_id: Optional batch identifier for tracking.
    """

    documents: List[DocumentChunk] = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="List of document chunks to ingest",
    )
    source: str = Field(
        default="manual",
        description="The default source for all documents",
    )
    batch_id: Optional[str] = Field(
        default=None,
        description="Optional batch identifier for tracking",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "documents": [
                        {
                            "content": "This is the content of the document...",
                            "file_path": "docs/readme.md",
                            "chunk_id": 0,
                        }
                    ],
                    "source": "manual",
                    "batch_id": "batch-001",
                }
            ]
        }
    }


class IngestResponse(BaseModel):
    """
    Response model for the /ingest endpoint.

    Attributes:
        success: Whether the ingestion was successful.
        message: A human-readable message about the operation.
        documents_processed: Number of documents successfully ingested.
        collection: The Qdrant collection name.
        source: The source of the ingested documents.
        batch_id: The batch identifier if provided.
    """

    success: bool = Field(
        ...,
        description="Whether the ingestion was successful",
    )
    message: str = Field(
        ...,
        description="A human-readable message about the operation",
    )
    documents_processed: int = Field(
        default=0,
        ge=0,
        description="Number of documents successfully ingested",
    )
    collection: str = Field(
        ...,
        description="The Qdrant collection name",
    )
    source: str = Field(
        ...,
        description="The source of the ingested documents",
    )
    batch_id: Optional[str] = Field(
        default=None,
        description="The batch identifier if provided",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "success": True,
                    "message": "Successfully ingested 10 documents",
                    "documents_processed": 10,
                    "collection": "team_brain",
                    "source": "github",
                    "batch_id": "batch-001",
                }
            ]
        }
    }
