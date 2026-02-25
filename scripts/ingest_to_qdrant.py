"""
Ingest Code to Qdrant Vector Database.

Chunks code from all 3 repositories and indexes into Qdrant for vector search.
"""

import asyncio
import logging

from app.core.config import get_settings
from app.core.state_manager import StateManager
from app.services.vector_store import init_vector_service, get_vector_service
from app.services.embedding_service import init_embedding_service
from app.services.gitlab_service import init_gitlab_service, get_gitlab_service
from app.services.git_ingestor import GitIngestor
from app.schemas.repo_config import RepoConfig, RepoCategory

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def main():
    """Ingest all repos into Qdrant."""
    logger.info("=" * 80)
    logger.info("📥 INGESTING CODE TO QDRANT")
    logger.info("=" * 80)
    
    settings = get_settings()
    
    # Initialize services
    logger.info("\n📦 Initializing services...")
    await init_vector_service(settings)
    await init_embedding_service(settings)
    await init_gitlab_service(settings)
    
    gitlab_service = await get_gitlab_service()
    vector_service = await get_vector_service()
    embedding_service = await init_embedding_service(settings)
    state_manager = StateManager()
    
    # Repositories to ingest
    repos = [
        {
            "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter",
            "branch": "develop",
            "project_tag": "camera-flutter",
            "description": "Flutter UI Module",
        },
        {
            "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/oh-camerasdk-flutter",
            "branch": "develop",
            "project_tag": "camera-sdk-flutter",
            "description": "Flutter SDK Plugin (Bridge Layer)",
        },
        {
            "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/android/OHCameraSDK-Android",
            "branch": "develop",
            "project_tag": "camera-sdk",
            "description": "Native Android SDK",
        },
    ]
    
    total_chunks = 0
    
    for repo in repos:
        logger.info(f"\n{'=' * 80}")
        logger.info(f"📥 INGESTING: {repo['project_tag']}")
        logger.info(f"   {repo['description']}")
        logger.info(f"={'=' * 80}")
        
        try:
            # Get authenticated clone URL
            clone_url = await gitlab_service.construct_clone_url(repo['url'])
            
            # Create RepoConfig
            repo_config = RepoConfig(
                url=repo['url'],
                branch=repo['branch'],
                category=RepoCategory.MAIN,
                clone_url=clone_url,
                context_description=repo['description'],
                project_tag=repo['project_tag'],
            )
            
            # Initialize ingestor with config
            ingestor = GitIngestor(
                vector_service=vector_service,
                embedding_service=embedding_service,
                state_manager=state_manager,
                repo_config=repo_config,
            )
            
            # Ingest with chunking
            stats = await ingestor.process_incremental(
                repo_url=repo['url'],
                branch=repo['branch'],
                clone_url=clone_url,
                context_description=repo['description'],
                project_tag=repo['project_tag'],
            )
            
            chunks = stats.get('total_chunks', 0)
            total_chunks += chunks
            
            logger.info(f"\n✅ Ingestion complete:")
            logger.info(f"   Files: {stats.get('files_processed', 0)}")
            logger.info(f"   Chunks: {chunks}")
            logger.info(f"   Mode: {stats.get('mode', 'unknown')}")
            
        except Exception as e:
            logger.error(f"❌ Failed to ingest {repo['project_tag']}: {e}")
            continue
    
    # Verify Qdrant
    logger.info(f"\n{'=' * 80}")
    logger.info("🔍 VERIFYING QDRANT")
    logger.info(f"={'=' * 80}")
    
    info = await vector_service.client.get_collection(settings.collection_name)
    logger.info(f"\n📊 Qdrant Statistics:")
    logger.info(f"   Collection: {settings.collection_name}")
    logger.info(f"   Total vectors: {info.points_count}")
    logger.info(f"   Ingested chunks: {total_chunks}")
    
    await vector_service.disconnect()
    
    logger.info(f"\n{'=' * 80}")
    if info.points_count > 0:
        logger.info("✅ QDRANT INGESTION SUCCESSFUL!")
        logger.info(f"   {info.points_count} code chunks indexed")
        logger.info("   Ready for semantic search! 🚀")
    else:
        logger.warning("⚠️  No vectors in Qdrant")
    logger.info(f"={'=' * 80}")


if __name__ == "__main__":
    asyncio.run(main())
