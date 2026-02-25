"""
Reset Knowledge Base Script - Clean Slate for Project-Centric Ingestion.

Deletes and re-creates the Qdrant collection to ensure data consistency.
Use this when switching to a new data model or clearing legacy data.
"""

import asyncio
import logging

from app.core.config import get_settings
from app.services.vector_store import VectorService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def reset_knowledge_base():
    """
    Delete and re-create Qdrant collection.
    
    WARNING: This will delete ALL existing vectors and metadata.
    """
    settings = get_settings()
    
    logger.warning("=" * 60)
    logger.warning("RESETTING KNOWLEDGE BASE")
    logger.warning("Collection: %s", settings.collection_name)
    logger.warning("This will DELETE ALL existing data!")
    logger.warning("=" * 60)
    
    # Initialize vector service
    vector_service = VectorService(settings)
    
    try:
        await vector_service.connect()
        # Check if collection exists
        collections = await vector_service.client.get_collections()
        collection_names = [c.name for c in collections.collections]
        
        if settings.collection_name in collection_names:
            logger.info("Deleting existing collection: %s", settings.collection_name)
            await vector_service.client.delete_collection(settings.collection_name)
            logger.info("✅ Collection deleted successfully")
        else:
            logger.info("Collection does not exist, skipping deletion")
        
        # Re-create collection
        logger.info("Creating fresh collection: %s", settings.collection_name)
        await vector_service.ensure_collection_exists()
        logger.info("✅ Collection created successfully")
        
        # Verify
        info = await vector_service.client.get_collection(settings.collection_name)
        logger.info("Collection info: %d vectors", info.points_count)
        
        logger.warning("=" * 60)
        logger.warning("✅ RESET COMPLETE")
        logger.warning("All legacy knowledge cleared.")
        logger.warning("Ready for Project-Centric ingestion.")
        logger.warning("=" * 60)
        
    except Exception as e:
        logger.error("Failed to reset knowledge base: %s", e)
        raise
    finally:
        await vector_service.disconnect()


if __name__ == "__main__":
    asyncio.run(reset_knowledge_base())
