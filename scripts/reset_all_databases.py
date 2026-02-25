"""
Comprehensive Database Reset Script.

Resets ALL databases for clean stress testing:
- Qdrant: Delete and re-create collection
- Neo4j: Clear all nodes and relationships
- Project State: Clear state.json

Use this before major ingestion tests to ensure clean slate.
"""

import asyncio
import logging
from pathlib import Path

from app.core.config import get_settings
from app.core.neo4j_driver import get_neo4j_driver, close_neo4j_driver
from app.services.vector_store import VectorService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def reset_qdrant(settings):
    """Reset Qdrant vector database."""
    logger.warning("=" * 60)
    logger.warning("RESETTING QDRANT")
    logger.warning("Collection: %s", settings.collection_name)
    logger.warning("=" * 60)
    
    vector_service = VectorService(settings)
    
    try:
        await vector_service.connect()
        
        # Check if collection exists
        collections = await vector_service.client.get_collections()
        collection_names = [c.name for c in collections.collections]
        
        if settings.collection_name in collection_names:
            logger.info("Deleting existing collection: %s", settings.collection_name)
            await vector_service.client.delete_collection(settings.collection_name)
            logger.info("✅ Qdrant collection deleted")
        else:
            logger.info("Qdrant collection does not exist, skipping deletion")
        
        # Re-create collection
        logger.info("Creating fresh Qdrant collection...")
        await vector_service.ensure_collection_exists()
        logger.info("✅ Qdrant collection created")
        
        # Verify
        info = await vector_service.client.get_collection(settings.collection_name)
        logger.info("Qdrant collection info: %d vectors", info.points_count)
        
    except Exception as e:
        logger.error("Failed to reset Qdrant: %s", e)
        raise
    finally:
        await vector_service.disconnect()


async def reset_neo4j():
    """Reset Neo4j graph database."""
    logger.warning("=" * 60)
    logger.warning("RESETTING NEO4J")
    logger.warning("This will DELETE ALL nodes and relationships!")
    logger.warning("=" * 60)
    
    try:
        neo4j_driver = await get_neo4j_driver()
        
        # Check current node count
        count_query = "MATCH (n) RETURN count(n) as node_count"
        result = await neo4j_driver.execute_query(count_query)
        node_count = result[0]["node_count"] if result else 0
        logger.info("Current Neo4j nodes: %d", node_count)
        
        if node_count > 0:
            # Delete all nodes and relationships
            delete_query = "MATCH (n) DETACH DELETE n"
            logger.info("Deleting all Neo4j nodes and relationships...")
            await neo4j_driver.execute_query(delete_query)
            logger.info("✅ Neo4j database cleared")
        else:
            logger.info("Neo4j database is already empty")
        
        # Verify
        result = await neo4j_driver.execute_query(count_query)
        final_count = result[0]["node_count"] if result else 0
        logger.info("Final Neo4j node count: %d", final_count)
        
        # Re-initialize schema
        logger.info("Re-initializing Neo4j schema...")
        await neo4j_driver.initialize_schema()
        logger.info("✅ Neo4j schema initialized")
        
    except Exception as e:
        logger.error("Failed to reset Neo4j: %s", e)
        raise
    finally:
        await close_neo4j_driver()


def reset_project_state():
    """Clear project state file."""
    logger.warning("=" * 60)
    logger.warning("RESETTING PROJECT STATE")
    logger.warning("=" * 60)
    
    state_file = Path("data/state.json")
    
    if state_file.exists():
        logger.info("Deleting state file: %s", state_file)
        state_file.unlink()
        logger.info("✅ State file deleted")
    else:
        logger.info("State file does not exist, skipping")
    
    # Ensure data directory exists
    state_file.parent.mkdir(parents=True, exist_ok=True)


async def reset_all():
    """Reset all databases and state."""
    logger.warning("=" * 80)
    logger.warning("🔥 COMPREHENSIVE DATABASE RESET")
    logger.warning("=" * 80)
    logger.warning("This will DELETE ALL data from:")
    logger.warning("  - Qdrant vector database")
    logger.warning("  - Neo4j graph database")
    logger.warning("  - Project state files")
    logger.warning("=" * 80)
    
    settings = get_settings()
    
    try:
        # Reset Qdrant
        await reset_qdrant(settings)
        
        # Reset Neo4j
        await reset_neo4j()
        
        # Reset state
        reset_project_state()
        
        logger.warning("=" * 80)
        logger.warning("✅ COMPREHENSIVE RESET COMPLETE")
        logger.warning("All databases cleared. Ready for clean ingestion.")
        logger.warning("=" * 80)
        
    except Exception as e:
        logger.error("Reset failed: %s", e)
        raise


if __name__ == "__main__":
    asyncio.run(reset_all())
