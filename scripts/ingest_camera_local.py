#!/usr/bin/env python3
"""
Ingest Camera Repos from LOCAL folders.

Ingests 3 camera repositories from local filesystem:
1. oh-camerasdk-flutter (SDK Flutter wrapper)
2. camera-module-flutter (Consumer module)
3. OHCameraSDK-Android (Native SDK)
"""

import asyncio
import logging
import os
import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Base path for repo roots (set REPO_BASE=/mnt/repos when running in Docker)
REPO_BASE = Path(os.environ.get("REPO_BASE", "/Users/huangan/VNPTSpace/new"))

from app.services.git_ingestor import GitIngestor
from app.services.embedding_service import init_embedding_service
from app.services.vector_store import init_vector_service
from app.core.neo4j_driver import Neo4jDriver
from app.schemas.repo_config import RepoConfig, RepoCategory
from app.core.config import get_settings
from app.services.neo4j_ingestor import Neo4jIngestor
from app.services.code_parser import CodeParser

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# Local folder paths (relative to REPO_BASE) — order: plugin (Dart+Kotlin), module (Dart), native SDK
LOCAL_REPOS = [
    {
        "path": "oh-camerasdk-flutter",
        "project_tag": "camera-sdk-flutter",
        "description": "Flutter SDK Plugin (Bridge Layer — Dart + Android Kotlin)",
        "neo4j_dual": True,  # Ingest both Dart and Kotlin plugin for full HANDLED_BY trace
    },
    {
        "path": "camera-module-flutter",
        "project_tag": "camera-flutter",
        "description": "Camera Module (Consumer — calls plugin)",
        "neo4j_dual": False,
    },
    {
        "path": "OHCameraSDK-Android",
        "project_tag": "camera-sdk",
        "description": "Native Android SDK (Handler Layer)",
        "neo4j_dual": False,
    },
]


async def ingest_local_repo(repo_info: dict, vector_service, embedding_service, neo4j_driver, neo4j_ingestor) -> dict:
    """Ingest a single local repository."""
    repo_path = REPO_BASE / repo_info["path"]
    repo_path = repo_path.resolve()

    if not repo_path.exists():
        logger.error(f"❌ Folder không tồn tại: {repo_path} (REPO_BASE={REPO_BASE})")
        return {"success": False, "error": "Folder not found"}
    
    repo_name = repo_path.name
    project_tag = repo_info["project_tag"]
    
    logger.info("=" * 80)
    logger.info(f"📥 INGESTING: {repo_name}")
    logger.info(f"   Path: {repo_info['path']}")
    logger.info(f"   Tag: {project_tag}")
    logger.info("=" * 80)
    
    start_time = time.time()
    
    try:
        # Create repo config
        repo_config = RepoConfig(
            url=str(repo_path),
            branch="local",
            category=RepoCategory.MAIN,
            context_description=repo_info["description"],
            project_tag=project_tag,
        )
        
        # Create ingestor
        ingestor = GitIngestor(
            vector_service=vector_service,
            embedding_service=embedding_service,
            repo_config=repo_config,
        )
        
        # Step 1: Walk and process files
        logger.info(f"📂 Đang quét folder: {repo_name}")
        chunks = await ingestor.walk_and_process_files(
            repo_path=repo_path,
            repo_name=repo_name,
            branch="local",
            project_tag=project_tag
        )
        
        if not chunks:
            logger.warning("⚠️  Không tìm thấy file nào để xử lý!")
            return {"success": False, "error": "No files found"}
        
        logger.info(f"✅ Đã xử lý:")
        logger.info(f"   📄 Files: {ingestor._stats['files_processed']}")
        logger.info(f"   🧩 Chunks: {len(chunks)}")
        
        # Step 2: Generate embeddings with Voyage AI
        logger.info(f"🧠 Đang tạo embeddings với Voyage AI cho {len(chunks)} chunks...")
        texts = [chunk["content"] for chunk in chunks]
        embeddings = await embedding_service.embed_texts(texts)
        logger.info("   ✅ Embeddings created!")
        
        # Step 3: Store to Qdrant
        logger.info(f"💾 Đang lưu vào Qdrant...")
        chunks_added = await vector_service.add_documents(
            documents=chunks,
            dense_vectors=embeddings["dense"],
            sparse_vectors=embeddings["sparse"],
        )
        logger.info(f"   ✅ Stored {chunks_added} chunks to Qdrant")
        
        # Step 4: Store to Neo4j with PROPER CODE PARSING (Methods, Signals, BridgeKeys)
        logger.info(f"🕸️  Đang lưu vào Neo4j với code parsing...")
        
        neo4j_stats = {"methods_created": 0, "signal_nodes_created": 0, "bridge_keys_created": 0}
        dual = repo_info.get("neo4j_dual", False)

        if dual:
            # Flutter plugin repo: ingest Dart first (BridgeKeys), then Kotlin (HANDLED_BY)
            logger.info("   [1/2] Neo4j: ingesting Dart (Flutter)...")
            stats_flutter = await neo4j_ingestor.ingest_repository(
                repo_path=str(repo_path),
                project_type="flutter",
                project_tag=project_tag,
            )
            for k in neo4j_stats:
                neo4j_stats[k] = neo4j_stats.get(k, 0) + stats_flutter.get(k, 0)
            logger.info("   [2/2] Neo4j: ingesting Kotlin plugin (onMethodCall → HANDLED_BY)...")
            stats_native = await neo4j_ingestor.ingest_repository(
                repo_path=str(repo_path),
                project_type="native",
                project_tag=project_tag,
            )
            for k in neo4j_stats:
                neo4j_stats[k] = neo4j_stats.get(k, 0) + stats_native.get(k, 0)
        else:
            project_type = "flutter" if "flutter" in project_tag.lower() else "native"
            neo4j_stats = await neo4j_ingestor.ingest_repository(
                repo_path=str(repo_path),
                project_type=project_type,
                project_tag=project_tag,
            )

        logger.info(f"   ✅ Neo4j: {neo4j_stats['methods_created']} methods, "
                   f"{neo4j_stats['signal_nodes_created']} signals, "
                   f"{neo4j_stats['bridge_keys_created']} bridge keys")
        
        elapsed = time.time() - start_time
        
        logger.info("=" * 80)
        logger.info(f"✅ HOÀN THÀNH: {repo_name}")
        logger.info(f"   Files: {ingestor._stats['files_processed']}")
        logger.info(f"   Chunks: {chunks_added}")
        logger.info(f"   Methods: {neo4j_stats['methods_created']}")
        logger.info(f"   Signals: {neo4j_stats['signal_nodes_created']}")
        logger.info(f"   BridgeKeys: {neo4j_stats['bridge_keys_created']}")
        logger.info(f"   Time: {elapsed:.2f}s")
        logger.info("=" * 80)
        
        return {
            "success": True,
            "repo": repo_name,
            "files": ingestor._stats['files_processed'],
            "chunks": chunks_added,
            "methods": neo4j_stats['methods_created'],
            "signals": neo4j_stats['signal_nodes_created'],
            "bridge_keys": neo4j_stats['bridge_keys_created'],
            "elapsed": elapsed
        }
        
    except Exception as e:
        logger.error(f"❌ Ingestion failed for {repo_name}: {e}", exc_info=True)
        return {
            "success": False,
            "repo": repo_name,
            "error": str(e)
        }


async def verify_ingestion(vector_service, neo4j_driver):
    """Verify Qdrant and Neo4j have data; print counts including HANDLED_BY."""
    from app.core.config import get_settings
    coll_name = get_settings().collection_name
    try:
        info = await vector_service.client.get_collection(coll_name)
        pts = info.points_count if hasattr(info, "points_count") else getattr(info, "points_count", 0)
        logger.info("\n📊 VERIFICATION (Qdrant + Neo4j)")
        logger.info("   Qdrant collection '%s': %s points", coll_name, pts)
    except Exception as e:
        logger.warning("   Qdrant count failed: %s", e)
    try:
        r = await neo4j_driver.execute_query("MATCH (n) RETURN count(n) AS c", {})
        nodes = (r or [{}])[0].get("c", 0)
        r2 = await neo4j_driver.execute_query(
            "MATCH ()-[r:HANDLED_BY]->() RETURN count(r) AS c", {}
        )
        handled = (r2 or [{}])[0].get("c", 0)
        logger.info("   Neo4j: %s nodes, %s HANDLED_BY edges (Flutter→Bridge→Native)", nodes, handled)
    except Exception as e:
        logger.warning("   Neo4j verification failed: %s", e)


async def main():
    """Main ingestion flow."""
    logger.info("\n" + "=" * 80)
    logger.info("🚀 CAMERA REPOS LOCAL INGESTION")
    logger.info("=" * 80)
    logger.info("Using Voyage AI: voyage-code-3 + rerank-2.5-lite")
    logger.info("=" * 80)

    # Initialize services
    settings = get_settings()
    
    logger.info("\n🔧 Initializing services...")
    vector_service = await init_vector_service(settings)
    logger.info("   ✅ Vector service (Qdrant) initialized")
    
    embedding_service = await init_embedding_service(settings)
    logger.info("   ✅ Embedding service (Voyage AI) initialized")
    
    neo4j_driver = Neo4jDriver(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
    )
    await neo4j_driver.health_check()
    logger.info("   ✅ Neo4j driver initialized")
    
    # Initialize Neo4j ingestor with code parser
    code_parser = CodeParser()
    neo4j_ingestor = Neo4jIngestor(neo4j_driver, code_parser)
    logger.info("   ✅ Neo4j ingestor with code parser initialized")
    
    # Ingest all repos
    results = []
    for repo_info in LOCAL_REPOS:
        result = await ingest_local_repo(
            repo_info,
            vector_service,
            embedding_service,
            neo4j_driver,
            neo4j_ingestor
        )
        results.append(result)
        
        # Small delay between repos
        await asyncio.sleep(2)
    
    # Verification: Qdrant + Neo4j counts
    await verify_ingestion(vector_service, neo4j_driver)

    # Close connections
    await neo4j_driver.close()

    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("📊 INGESTION SUMMARY")
    logger.info("=" * 80)

    successful = sum(1 for r in results if r.get("success"))
    logger.info(f"Successful: {successful}/{len(LOCAL_REPOS)}")

    for result in results:
        if result.get("success"):
            logger.info(f"✅ {result['repo']}")
            logger.info(f"   Files: {result['files']}, Chunks: {result['chunks']}")
            logger.info(f"   Methods: {result.get('methods', 0)}, Signals: {result.get('signals', 0)}, BridgeKeys: {result.get('bridge_keys', 0)}")
        else:
            logger.info(f"❌ {result.get('repo', 'Unknown')}: {result.get('error', 'Unknown error')}")

    logger.info("\n" + "=" * 80)
    if successful == len(LOCAL_REPOS):
        logger.info("🎉 ALL REPOS INGESTED SUCCESSFULLY!")
    else:
        logger.warning("⚠️  Some repos failed to ingest")
    logger.info("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
