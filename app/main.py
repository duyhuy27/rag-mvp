"""
Team Brain - FastAPI Application Entry Point.

This module configures and initializes the FastAPI application with:
- Lifespan manager for startup/shutdown events
- CORS middleware configuration
- API router registration
- Global exception handlers
"""

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import chat, deps, feedback, ingest, ingest_doc, metadata, project_manager, review
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.neo4j_driver import close_neo4j_driver, get_neo4j_driver
from app.services.embedding_service import (
    init_embedding_service,
    shutdown_embedding_service,
)
from app.services.rag_engine import (
    init_rag_engine,
    shutdown_rag_engine,
)
from app.services.vector_store import (
    get_vector_service,
    init_vector_service,
    shutdown_vector_service,
)
from app.services.gitlab_service import (
    init_gitlab_service,
    shutdown_gitlab_service,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Manage application lifespan events.

    Handles startup and shutdown procedures including:
    - Qdrant connection initialization
    - Collection creation (idempotent)
    - Resource cleanup on shutdown

    Args:
        app: The FastAPI application instance.

    Yields:
        None: Control is passed to the application.
    """
    
    settings = get_settings()

    # ================================
    # Startup
    # ================================
    logger.info("Starting Team Brain API...")
    logger.info("Qdrant URL: %s", settings.qdrant_url)
    logger.info("Collection: %s", settings.collection_name)
    logger.info("Embedding Model: %s", settings.embedding_model_name)
    

    try:
        
        # Initialize vector store service
        vector_service = await init_vector_service(settings)
        logger.info("Vector service initialized successfully")

        # Log collection status
        health = await vector_service.health_check()
        logger.info("Qdrant connected - Collections: %s", health["collections"])
        

        # Initialize embedding service (loads ML models)
        logger.info("Loading embedding models (this may take a moment)...")
        await init_embedding_service(settings)
        logger.info("Embedding service initialized successfully")

        # Initialize RAG engine
        await init_rag_engine(settings)
        logger.info("RAG engine initialized successfully")

        # Initialize GitLab service
        await init_gitlab_service(settings)
        logger.info("GitLab service initialized successfully")

        # Initialize Neo4j driver (Phase 4: Graph RAG)
        
        try:
            neo4j_driver = await get_neo4j_driver()
            neo4j_health = await neo4j_driver.health_check()
            logger.info("Neo4j connected successfully: %s", neo4j_health)
            
        except Exception as neo4j_error:
            logger.warning("Neo4j initialization failed (optional feature): %s", neo4j_error)
            

    except Exception as e:
        logger.error("Failed to initialize services: %s", str(e))
        
        
        # Allow app to start even if services are not available
        # Health check will report unhealthy status
        logger.warning("Application starting in degraded mode")

    
    yield

    # ================================
    # Shutdown
    # ================================
    logger.info("Shutting down Team Brain API...")
    await close_neo4j_driver()
    await shutdown_gitlab_service()
    await shutdown_rag_engine()
    await shutdown_embedding_service()
    await shutdown_vector_service()
    logger.info("Cleanup complete")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        FastAPI: The configured FastAPI application instance.
    """
    settings = get_settings()

    app = FastAPI(
        title="Team Brain",
        description="Enterprise RAG Platform - Your team's intelligent knowledge base",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ================================
    # CORS Middleware
    # ================================
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.debug_mode else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ================================
    # Exception Handlers
    # ================================
    register_exception_handlers(app)

    # ================================
    # API Routes
    # ================================
    app.include_router(
        chat.router,
        prefix="/api/v1",
        tags=["Chat"],
    )
    app.include_router(
        feedback.router,
        prefix="/api/v1",
        tags=["Feedback"],
    )
    app.include_router(
        metadata.router,
        prefix="/api/v1",
        tags=["Metadata"],
    )
    app.include_router(
        ingest.router,
        prefix="/api/v1",
        tags=["Ingestion"],
    )
    app.include_router(
        project_manager.router,
        tags=["Projects"],
    )
    app.include_router(
        ingest_doc.router,
        tags=["Document Ingestion"],
    )
    
    # Phase 4: Cross-Platform Code Review (Graph RAG)
    app.include_router(
        review.router,
        prefix="/api/v1",
        tags=["Code Review"],
    )

    # ================================
    # Static Files (Graph Visualization)
    # ================================
    try:
        app.mount("/static", StaticFiles(directory="app/static"), name="static")
        logger.info("Static files mounted at /static")
    except Exception as e:
        logger.warning("Failed to mount static files: %s", e)

    # ================================
    # Health Check Endpoint
    # ================================
    @app.get("/health", tags=["Health"])
    async def health_check() -> Dict[str, Any]:
        """
        Health check endpoint that verifies Qdrant connectivity.

        Returns:
            Dict with health status and component information.
        """
        
        try:
            vector_service = await get_vector_service()
            qdrant_health = await vector_service.health_check()

            
            return {
                "status": "healthy",
                "version": "0.1.0",
                "components": {
                    "api": "healthy",
                    "qdrant": qdrant_health,
                },
            }
        except Exception as e:
            logger.error("Health check failed: %s", str(e))
            
            
            return {
                "status": "unhealthy",
                "version": "0.1.0",
                "components": {
                    "api": "healthy",
                    "qdrant": {
                        "status": "unhealthy",
                        "error": str(e),
                    },
                },
            }

    @app.get("/", tags=["Root"])
    async def root() -> Dict[str, str]:
        """
        Root endpoint with API information.

        Returns:
            Dict with welcome message and documentation links.
        """
        return {
            "message": "Welcome to Team Brain API",
            "docs": "/docs",
            "health": "/health",
            "visualization": "/static/graph_visualization.html",
            "features": {
                "rag": "Retrieval-Augmented Generation",
                "graph_review": "Cross-Platform Code Review (Neo4j)",
            },
        }

    return app


# Create the FastAPI application instance
app = create_app()
