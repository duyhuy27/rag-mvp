"""
Chat Schemas Module.

Pydantic models for chat endpoint request/response validation.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SourceDocument(BaseModel):
    """
    Represents a source document retrieved for context.

    Attributes:
        content: The text content of the document chunk.
        source: The origin type (e.g., "github", "confluence").
        file_path: The full path to the source file.
        score: The relevance score from hybrid search.
        metadata: Additional metadata from the document.
    """

    content: str = Field(
        ...,
        description="The text content of the document chunk",
    )
    source: str = Field(
        default="manual",
        description="The origin type of the document",
    )
    file_path: Optional[str] = Field(
        default=None,
        description="The full path to the source file",
    )
    score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="The relevance score from search",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata",
    )


class ChatRequest(BaseModel):
    """
    Request model for the /chat endpoint.

    Attributes:
        query: The user's question or query.
        filter: Optional filter conditions for retrieval.
        top_k: Number of documents to retrieve.
    """

    query: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="The user's question or query",
        json_schema_extra={"example": "How do I implement authentication in FastAPI?"},
    )
    filter: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional filter conditions for retrieval",
        json_schema_extra={"example": {"source": "github", "repo_name": "team-brain"}},
    )
    top_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=20,
        description="Number of documents to retrieve",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "query": "How do I implement authentication in FastAPI?",
                    "filter": {"source": "github"},
                    "top_k": 5,
                }
            ]
        }
    }


class ChatResponse(BaseModel):
    """
    Response model for the /chat endpoint.

    Attributes:
        answer: The AI-generated response.
        sources: List of source documents used for context.
        model: The LLM model used for generation.
    """

    answer: str = Field(
        ...,
        description="The AI-generated response",
    )
    sources: List[SourceDocument] = Field(
        default_factory=list,
        description="List of source documents used for context",
    )
    model: str = Field(
        ...,
        description="The LLM model used for generation",
        json_schema_extra={"example": "anthropic/claude-3-haiku"},
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "answer": "To implement authentication in FastAPI, you can use OAuth2 with Password flow...",
                    "sources": [
                        {
                            "content": "FastAPI provides OAuth2 security utilities...",
                            "source": "github",
                            "file_path": "docs/security.md",
                            "score": 0.95,
                            "metadata": {},
                        }
                    ],
                    "model": "anthropic/claude-3-haiku",
                }
            ]
        }
    }
