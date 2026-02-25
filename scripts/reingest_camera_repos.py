#!/usr/bin/env python3
"""
Re-ingest Camera Repos with AST Metadata.

This script re-ingests the 3 camera repos with full AST chunking to populate
AST metadata (function_name, line_start, line_end, chunk_type, ast_node_type).

Fixes Issue 3.3: Ensure AST metadata is present in all chunks.
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.core.config import get_settings
from app.services.git_ingestor import GitIngestor
from app.services.embedding_service import get_embedding_service
from app.services.vector_store import get_vector_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def reingest_local_repos():
    """
    Re-ingest camera repos from local directories with AST metadata.
    """
    repos = [
        {
            "path": "/Users/huangan/VNPTSpace/new/oh-camerasdk-flutter",
            "name": "oh-camerasdk-flutter",
            "project_tag": "camera-sdk",
            "branch": "main",
        },
        {
            "path": "/Users/huangan/VNPTSpace/new/OHCameraSDK-Android",
            "name": "OHCameraSDK-Android",
            "project_tag": "camera-sdk",
            "branch": "main",
        },
        {
            "path": "/Users/huangan/VNPTSpace/new/camera-module-flutter",
            "name": "camera-module-flutter",
            "project_tag": "camera-sdk",
            "branch": "main",
        },
    ]
    
    settings = get_settings()
    
    # Initialize services
    logger.info("Initializing embedding and vector services...")
    embedding_service = await get_embedding_service()
    vector_service = await get_vector_service()
    
    # Create ingestor
    ingestor = GitIngestor(
        embedding_service=embedding_service,
        vector_service=vector_service,
        settings=settings,
    )
    
    logger.info("=" * 80)
    logger.info("🚀 Starting re-ingestion of 3 camera repos with AST metadata")
    logger.info("=" * 80)
    
    total_chunks = 0
    
    for i, repo in enumerate(repos, 1):
        repo_path = Path(repo["path"])
        
        if not repo_path.exists():
            logger.error(f"❌ Repo not found: {repo_path}")
            continue
        
        logger.info("")
        logger.info(f"[{i}/3] Processing: {repo['name']}")
        logger.info(f"  Path: {repo_path}")
        logger.info(f"  Project Tag: {repo['project_tag']}")
        logger.info("-" * 80)
        
        try:
            # Ingest from local directory
            result = await ingestor.ingest_local_directory(
                local_path=str(repo_path),
                repo_name=repo["name"],
                branch=repo["branch"],
                project_tag=repo["project_tag"],
                force_reingest=True,  # Force re-ingestion to update AST metadata
            )
            
            chunks_count = result.get("chunks_added", 0)
            total_chunks += chunks_count
            
            logger.info(f"✅ Successfully ingested {repo['name']}: {chunks_count} chunks")
            logger.info(f"  Files processed: {result.get('files_processed', 0)}")
            logger.info(f"  Commit: {result.get('commit_hash', 'N/A')[:8]}")
            
        except Exception as e:
            logger.error(f"❌ Failed to ingest {repo['name']}: {e}", exc_info=True)
    
    logger.info("")
    logger.info("=" * 80)
    logger.info(f"✅ Re-ingestion completed!")
    logger.info(f"📊 Total chunks indexed: {total_chunks}")
    logger.info("=" * 80)
    logger.info("")
    logger.info("🔍 AST Metadata included:")
    logger.info("  - function_name: Name of the function/method")
    logger.info("  - line_start: Starting line number")
    logger.info("  - line_end: Ending line number")
    logger.info("  - chunk_type: Type (method, class, function, paragraph)")
    logger.info("  - ast_node_type: Tree-sitter node type")
    logger.info("")
    logger.info("🎯 Next steps:")
    logger.info("  1. Test with /chat endpoint: Standard chat with Graph RAG")
    logger.info("  2. Test with /chat/deep-search: Multi-agent workflow with Graph RAG")
    logger.info("")


if __name__ == "__main__":
    try:
        asyncio.run(reingest_local_repos())
    except KeyboardInterrupt:
        logger.info("\n⚠️ Interrupted by user")
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}", exc_info=True)
        sys.exit(1)
