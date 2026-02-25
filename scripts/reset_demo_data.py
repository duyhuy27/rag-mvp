
import asyncio
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from app.core.config import get_settings
from app.services.vector_store import init_vector_service, get_vector_service
from app.services.neo4j_store import init_neo4j_store, get_neo4j_store, shutdown_neo4j_store
from app.services.git_ingestor import GitIngestor, run_git_ingestion
from app.services.neo4j_ingestor import Neo4jIngestor

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def main():
    settings = get_settings()
    
    logger.info("🚀 STARTING DEMO DATA RESET...")
    
    # Init Services
    logger.info("Initializing services...")
    vector_service = await init_vector_service(settings)
    neo4j_store = await init_neo4j_store(settings)
    
    # 1. CLEAN DATA
    logger.info("\n🧹 CLEANING DATABASES...")
    try:
        # Clear Vector Store
        await vector_service.client.delete_collection(settings.collection_name)
        logger.info(f"✅ Deleted vector collection: {settings.collection_name}")
        await vector_service.ensure_collection_exists()
        
        # Clear Neo4j
        await neo4j_store.run_query("MATCH (n) DETACH DELETE n")
        logger.info("✅ Cleared Neo4j database")
        
    except Exception as e:
        logger.error(f"Error cleaning data: {e}")
        return

    # 2. DEFINE REPOS TO INGEST (Critical for Demo)
    repos = [
        {
            "name": "oh-camerasdk-flutter",
            "path": "/Users/huangan/VNPTSpace/new/oh-camerasdk-flutter",
            "branch": "main" 
        },
        {
            "name": "camera-module-flutter",
            "path": "/Users/huangan/VNPTSpace/new/camera-module-flutter",
            "branch": "develop"
        },
        {
            "name": "OHCameraSDK-Android",
            "path": "/Users/huangan/VNPTSpace/new/OHCameraSDK-Android",
            "branch": "main"
        }
    ]
    
    # 3. RUN INGESTION (Vector + Graph)
    ingestor = GitIngestor()
    neo4j_ingestor = Neo4jIngestor(neo4j_store)
    
    for repo in repos:
        logger.info(f"\n📦 INGESTING REPO: {repo['name']}...")
        
        # Vector Ingestion (Local Path)
        try:
            logger.info(f"  - Running Vector Ingestion for {repo['name']}...")
            await run_git_ingestion(
                repo_url=repo['path'], # Local path as URL
                local_path=True,
                project_tag=repo['name']
            )
            logger.info(f"  ✅ Vector Ingestion complete for {repo['name']}")
            
            # Graph Ingestion
            logger.info(f"  - Running Graph Ingestion for {repo['name']}...")
            await neo4j_ingestor.ingest_repository(
                repo_path=repo['path'],
                repo_name=repo['name'],
                branch=repo['branch']
            )
            logger.info(f"  ✅ Graph Ingestion complete for {repo['name']}")
            
        except Exception as e:
            logger.error(f"❌ Failed to ingest {repo['name']}: {e}")

    logger.info("\n🎉 DEMO DATA RESET COMPLETE!")
    await shutdown_neo4j_store()

if __name__ == "__main__":
    asyncio.run(main())
