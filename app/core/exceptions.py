"""
Global Exception Handlers Module.

Provides centralized exception handling for the FastAPI application.
All exceptions are logged with context and converted to standardized
HTTP responses.
"""

import logging
from typing import Any, Dict

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

# Configure module logger
logger = logging.getLogger(__name__)


class TeamBrainException(Exception):
    """
    Base exception class for Team Brain application.

    All custom exceptions should inherit from this class to ensure
    consistent error handling and logging.

    Attributes:
        message: Human-readable error message.
        status_code: HTTP status code for the error response.
        details: Optional additional details about the error.
    """

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Dict[str, Any] | None = None,
    ) -> None:
        """
        Initialize the exception.

        Args:
            message: Human-readable error message.
            status_code: HTTP status code for the error response.
            details: Optional additional details about the error.
        """
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class VectorStoreException(TeamBrainException):
    """Exception raised for vector store related errors."""

    def __init__(self, message: str, details: Dict[str, Any] | None = None) -> None:
        """
        Initialize vector store exception.

        Args:
            message: Human-readable error message.
            details: Optional additional details about the error.
        """
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
        )


class RAGEngineException(TeamBrainException):
    """Exception raised for RAG engine related errors."""

    def __init__(self, message: str, details: Dict[str, Any] | None = None) -> None:
        """
        Initialize RAG engine exception.

        Args:
            message: Human-readable error message.
            details: Optional additional details about the error.
        """
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


class IngestionException(TeamBrainException):
    """Exception raised for document ingestion errors."""

    def __init__(self, message: str, details: Dict[str, Any] | None = None) -> None:
        """
        Initialize ingestion exception.

        Args:
            message: Human-readable error message.
            details: Optional additional details about the error.
        """
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details,
        )


class EmbeddingException(TeamBrainException):
    """Exception raised for embedding generation errors."""

    def __init__(self, message: str, details: Dict[str, Any] | None = None) -> None:
        """
        Initialize embedding exception.

        Args:
            message: Human-readable error message.
            details: Optional additional details about the error.
        """
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


class DatabaseError(TeamBrainException):
    """Exception raised for database (Neo4j, PostgreSQL) errors."""

    def __init__(self, message: str, details: Dict[str, Any] | None = None) -> None:
        """
        Initialize database exception.

        Args:
            message: Human-readable error message.
            details: Optional additional details about the error.
        """
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
        )


async def team_brain_exception_handler(
    request: Request, exc: TeamBrainException
) -> JSONResponse:
    """
    Handle TeamBrainException and return standardized JSON response.

    Args:
        request: The incoming HTTP request.
        exc: The TeamBrainException that was raised.

    Returns:
        JSONResponse: Standardized error response with status code.
    """
    logger.error(
        "TeamBrainException: %s | Path: %s | Details: %s",
        exc.message,
        request.url.path,
        exc.details,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": True,
            "message": exc.message,
            "details": exc.details,
            "path": str(request.url.path),
        },
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """
    Handle HTTPException and return standardized JSON response.

    Args:
        request: The incoming HTTP request.
        exc: The HTTPException that was raised.

    Returns:
        JSONResponse: Standardized error response with status code.
    """
    logger.warning(
        "HTTPException: %s | Status: %d | Path: %s",
        exc.detail,
        exc.status_code,
        request.url.path,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": True,
            "message": str(exc.detail),
            "path": str(request.url.path),
        },
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Handle unexpected exceptions and return standardized JSON response.

    This handler catches all unhandled exceptions to prevent leaking
    internal error details to clients.

    Args:
        request: The incoming HTTP request.
        exc: The exception that was raised.

    Returns:
        JSONResponse: Standardized 500 error response.
    """
    logger.exception(
        "Unexpected error: %s | Path: %s",
        str(exc),
        request.url.path,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": True,
            "message": "An unexpected error occurred. Please try again later.",
            "path": str(request.url.path),
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """
    Register all exception handlers with the FastAPI application.

    This function should be called during application startup to ensure
    all exceptions are properly handled.

    Args:
        app: The FastAPI application instance.
    """
    app.add_exception_handler(TeamBrainException, team_brain_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)
