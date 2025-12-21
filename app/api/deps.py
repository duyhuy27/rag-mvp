"""
Dependency Injection Module.

Provides FastAPI dependencies for database connections,
services, and configuration access.
"""

from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.state_manager import StateManager
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.gitlab_service import GitLabService, get_gitlab_service
from app.services.rag_engine import RAGEngine, get_rag_engine
from app.services.vector_store import VectorService, get_vector_service


def get_state_manager() -> StateManager:
    """
    Get StateManager singleton instance.
    
    The StateManager is a singleton, so this will always return
    the same instance across all requests.
    
    Returns:
        StateManager: Singleton instance for state tracking.
    """
    return StateManager()


# Type aliases for cleaner dependency injection
SettingsDep = Annotated[Settings, Depends(get_settings)]
VectorServiceDep = Annotated[VectorService, Depends(get_vector_service)]
RAGEngineDep = Annotated[RAGEngine, Depends(get_rag_engine)]
EmbeddingServiceDep = Annotated[EmbeddingService, Depends(get_embedding_service)]
GitLabServiceDep = Annotated[GitLabService, Depends(get_gitlab_service)]
StateManagerDep = Annotated[StateManager, Depends(get_state_manager)]
