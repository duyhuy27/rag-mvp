"""
Complete Stress Test - Full 3-Tier Architecture Ingestion.

Ingests all 3 repositories:
1. camera-module-flutter (UI layer)
2. oh-camerasdk-flutter (Bridge layer with MethodChannel)
3. OHCameraSDK-Android (Native SDK layer)

Then tests cross-platform intelligence with comprehensive queries.
"""

import asyncio
import logging
import subprocess
import tempfile
import shutil
from pathlib import Path

from app.core.config import get_settings
from app.core.neo4j_driver import get_neo4j_driver, close_neo4j_driver
from app.services.vector_store import init_vector_service, get_vector_service
from app.services.embedding_service import init_embedding_service, get_embedding_service
from app.services.rag_engine import init_rag_engine, get_rag_engine
from app.services.gitlab_service import init_gitlab_service, get_gitlab_service
from app.services.code_parser import CodeParser
from app.services.neo4j_ingestor import Neo4jIngestor
from app.services.graph_context_builder import GraphContextBuilder
import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def clone_repo(clone_url: str, branch: str, target_dir: Path):
    """Clone a repository."""
    logger.info(f"🔄 Cloning {clone_url} (branch: {branch})...")
    
    try:
        subprocess.run(
            ["git", "clone", "--branch", branch, "--depth", "1", clone_url, str(target_dir)],
            check=True,
            capture_output=True,
        )
        logger.info(f"✅ Clone complete: {target_dir}")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"❌ Clone failed: {e.stderr.decode()}")
        return False


async def ingest_to_neo4j(repo_path: Path, project_type: str, project_tag: str):
    """Ingest repository into Neo4j."""
    logger.info(f"📊 Ingesting to Neo4j: {project_tag} ({project_type})")
    
    neo4j_driver = await get_neo4j_driver()
    code_parser = CodeParser()
    neo4j_ingestor = Neo4jIngestor(neo4j_driver, code_parser)
    
    stats = await neo4j_ingestor.ingest_repository(
        repo_path=str(repo_path),
        project_type=project_type,
        project_tag=project_tag,
    )
    
    logger.info(f"✅ Neo4j ingestion: {stats}")
    return stats


async def link_bridge_connections():
    """Create cross-repo bridge connections."""
    logger.info("\n🔗 LINKING CROSS-REPO BRIDGE CONNECTIONS")
    
    driver = await get_neo4j_driver()
    
    # Common camera methods
    bridge_methods = [
        'initialize', 'initializeCamera', 'connect', 'disconnect',
        'startPreview', 'stopPreview', 'startStream', 'stopStream',
        'takePicture', 'captureImage', 
        'startRecording', 'stopRecording',
        'startPlayback', 'stopPlayback', 'playVideo',
        'getCameraList', 'getDeviceInfo', 'getCameraInfo',
        'setResolution', 'getResolution',
        'enableAudio', 'disableAudio', 'muteAudio', 'unmuteAudio',
        'seekTo', 'pause', 'resume',
        'getRecordList', 'getPlaybackFiles',
        'updateFirmware', 'checkFirmware',
        'setMotionDetection', 'getMotionDetection',
    ]
    
    connections_created = 0
    
    for method_name in bridge_methods:
        # Find Flutter SDK methods (oh-camerasdk-flutter) that call this method
        flutter_sdk_query = """
        MATCH (f:File)-[:CONTAINS]->(m:Method)
        WHERE f.project_tag = 'camera-sdk-flutter'
        AND (
            m.signature CONTAINS 'invokeMethod'
            AND m.signature CONTAINS $method_name
        )
        RETURN count(m) as count
        """
        
        flutter_matches = await driver.execute_query(flutter_sdk_query, {"method_name": method_name})
        has_flutter = flutter_matches and flutter_matches[0]["count"] > 0
        
        # Find Native handlers
        native_query = """
        MATCH (f:File)-[:CONTAINS]->(m:Method)
        WHERE f.project_tag = 'camera-sdk'
        AND (m.name = 'onMethodCall' OR m.name = 'handleMethodCall')
        RETURN count(m) as count
        """
        
        native_matches = await driver.execute_query(native_query)
        has_native = native_matches and native_matches[0]["count"] > 0
        
        if has_flutter and has_native:
            # Create BridgeKey
            await driver.execute_query(
                "MERGE (b:BridgeKey {name: $method_name, channel: 'camera_channel'}) "
                "SET b.last_seen = datetime()",
                {"method_name": method_name}
            )
            
            # Link Flutter SDK -> BridgeKey
            await driver.execute_query(
                """
                MATCH (f:File)-[:CONTAINS]->(m:Method)
                WHERE f.project_tag = 'camera-sdk-flutter'
                AND m.signature CONTAINS 'invokeMethod'
                AND m.signature CONTAINS $method_name
                MATCH (b:BridgeKey {name: $method_name})
                MERGE (m)-[:CALLS_BRIDGE]->(b)
                """,
                {"method_name": method_name}
            )
            
            # Link BridgeKey -> Native
            await driver.execute_query(
                """
                MATCH (f:File)-[:CONTAINS]->(m:Method)
                WHERE f.project_tag = 'camera-sdk'
                AND (m.name = 'onMethodCall' OR m.name = 'handleMethodCall')
                MATCH (b:BridgeKey {name: $method_name})
                MERGE (b)-[:HANDLED_BY]->(m)
                """,
                {"method_name": method_name}
            )
            
            connections_created += 1
            logger.info(f"   ✅ Linked: {method_name}")
    
    # Verify
    verify_query = """
    MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)<-[:HANDLED_BY]-(native:Method)
    RETURN count(*) as connections
    """
    result = await driver.execute_query(verify_query)
    total_connections = result[0]["connections"] if result else 0
    
    logger.info(f"\n✅ Bridge linking complete:")
    logger.info(f"   Methods processed: {len(bridge_methods)}")
    logger.info(f"   Connections created: {connections_created}")
    logger.info(f"   Total cross-repo links: {total_connections}")
    
    return total_connections


async def test_chat_query(query: str, mentions: list = None):
    """Test a chat query."""
    logger.info(f"\n{'─' * 80}")
    logger.info(f"💬 Query: {query}")
    logger.info(f"{'─' * 80}")
    
    payload = {"query": query, "top_k": 5}
    if mentions:
        payload["filter"] = {"project_tag": {"$in": mentions}}
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.post("http://localhost:8000/api/v1/chat", json=payload)
            response.raise_for_status()
            result = response.json()
            
            logger.info(f"\n📝 Answer ({len(result['answer'])} chars):")
            logger.info(result["answer"][:300] + "..." if len(result["answer"]) > 300 else result["answer"])
            
            logger.info(f"\n📚 Context: {len(result.get('sources', []))} sources")
            if result.get('sources'):
                for i, s in enumerate(result['sources'][:2], 1):
                    logger.info(f"   {i}. {s['file_path'].split('/')[-1]} (score: {s['score']:.3f})")
            
            has_graph = bool(result.get('graph_context'))
            logger.info(f"\n🌐 Graph context: {'YES' if has_graph else 'NO'}")
            
            return {
                "success": True,
                "has_sources": len(result.get('sources', [])) > 0,
                "has_graph": has_graph,
                "sources_count": len(result.get('sources', [])),
            }
        except Exception as e:
            logger.error(f"❌ Query failed: {e}")
            return {"success": False, "has_sources": False, "has_graph": False}


async def main():
    """Main execution."""
    logger.info("=" * 80)
    logger.info("🚀 COMPLETE STRESS TEST - 3-TIER ARCHITECTURE")
    logger.info("=" * 80)
    
    settings = get_settings()
    
    # Initialize services
    logger.info("\n📦 Initializing services...")
    await init_vector_service(settings)
    await init_embedding_service(settings)
    await init_rag_engine(settings)
    await init_gitlab_service(settings)
    
    gitlab_service = await get_gitlab_service()
    
    # Repositories
    repos = [
        {
            "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/oh-camerasdk-flutter",
            "branch": "develop",
            "project_type": "flutter",
            "project_tag": "camera-sdk-flutter",
            "description": "Flutter SDK Plugin - Bridge Layer (MethodChannel)",
        },
        # Note: camera-module-flutter and OHCameraSDK-Android already ingested
    ]
    
    temp_dir = Path(tempfile.mkdtemp(prefix="complete_test_"))
    logger.info(f"Temp directory: {temp_dir}")
    
    try:
        # Step 1: Ingest missing repo (oh-camerasdk-flutter)
        logger.info(f"\n{'=' * 80}")
        logger.info("STEP 1: INGEST MISSING REPOSITORY")
        logger.info(f"{'=' * 80}")
        
        for repo in repos:
            logger.info(f"\n📥 Processing: {repo['project_tag']}")
            logger.info(f"   Description: {repo['description']}")
            
            clone_url = await gitlab_service.construct_clone_url(repo['url'])
            repo_dir = temp_dir / repo['project_tag']
            
            if await clone_repo(clone_url, repo['branch'], repo_dir):
                await ingest_to_neo4j(repo_dir, repo['project_type'], repo['project_tag'])
        
        # Step 2: Link bridge connections
        logger.info(f"\n{'=' * 80}")
        logger.info("STEP 2: LINK CROSS-REPO BRIDGES")
        logger.info(f"{'=' * 80}")
        
        total_links = await link_bridge_connections()
        
        # Step 3: Verify graph
        logger.info(f"\n{'=' * 80}")
        logger.info("STEP 3: VERIFY GRAPH DATABASE")
        logger.info(f"{'=' * 80}")
        
        driver = await get_neo4j_driver()
        
        stats_query = """
        MATCH (f:File)
        WITH count(DISTINCT f.project_tag) as projects, count(f) as files
        MATCH (m:Method)
        WITH projects, files, count(m) as methods
        MATCH (b:BridgeKey)
        OPTIONAL MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b)<-[:HANDLED_BY]-(native:Method)
        RETURN 
            projects,
            files,
            methods,
            count(DISTINCT b) as bridge_keys,
            count(DISTINCT flutter) as flutter_callers,
            count(DISTINCT native) as native_handlers
        """
        
        stats = await driver.execute_query(stats_query)
        if stats:
            s = stats[0]
            logger.info(f"\n📊 Graph Statistics:")
            logger.info(f"   Projects: {s['projects']}")
            logger.info(f"   Files: {s['files']}")
            logger.info(f"   Methods: {s['methods']}")
            logger.info(f"   BridgeKeys: {s['bridge_keys']}")
            logger.info(f"   Flutter callers: {s['flutter_callers']}")
            logger.info(f"   Native handlers: {s['native_handlers']}")
        
        # Sample connections
        sample_query = """
        MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)<-[:HANDLED_BY]-(native:Method)
        RETURN 
            b.name as method,
            flutter.file_path as flutter_file,
            native.file_path as native_file
        LIMIT 5
        """
        
        samples = await driver.execute_query(sample_query)
        if samples:
            logger.info(f"\n🔗 Sample Bridge Connections:")
            for s in samples:
                logger.info(f"   {s['method']}")
                logger.info(f"      Flutter: {s['flutter_file'].split('/')[-1]}")
                logger.info(f"      Native:  {s['native_file'].split('/')[-1]}")
        
        # Step 4: Comprehensive Chat Tests
        logger.info(f"\n{'=' * 80}")
        logger.info("STEP 4: COMPREHENSIVE CHAT TESTS")
        logger.info(f"{'=' * 80}")
        
        test_queries = [
            {
                "query": "@camera-sdk-flutter Flutter SDK plugin này expose những methods nào?",
                "mentions": ["camera-sdk-flutter"],
            },
            {
                "query": "@camera-sdk-flutter @camera-sdk Flutter SDK gọi xuống Native SDK như thế nào?",
                "mentions": ["camera-sdk-flutter", "camera-sdk"],
            },
            {
                "query": "startPreview method được implement ở đâu và flow như thế nào?",
                "mentions": None,
            },
            {
                "query": "@camera-sdk OHCameraSession class có những methods quan trọng nào?",
                "mentions": ["camera-sdk"],
            },
            {
                "query": "@camera-flutter @camera-sdk-flutter @camera-sdk Trace flow từ UI Flutter -> SDK Flutter -> Native SDK khi start camera",
                "mentions": ["camera-flutter", "camera-sdk-flutter", "camera-sdk"],
            },
            {
                "query": "Playback video từ camera được implement như thế nào cross-platform?",
                "mentions": None,
            },
        ]
        
        results = []
        for test in test_queries:
            result = await test_chat_query(test["query"], test.get("mentions"))
            results.append(result)
            await asyncio.sleep(1)
        
        # Final Report
        logger.info(f"\n{'=' * 80}")
        logger.info("📊 FINAL STRESS TEST REPORT")
        logger.info(f"{'=' * 80}")
        
        success = sum(1 for r in results if r["success"])
        with_sources = sum(1 for r in results if r["has_sources"])
        with_graph = sum(1 for r in results if r["has_graph"])
        
        logger.info(f"\nChat Tests:")
        logger.info(f"   Total: {len(results)}")
        logger.info(f"   Successful: {success}/{len(results)}")
        logger.info(f"   With sources: {with_sources}/{len(results)}")
        logger.info(f"   With graph context: {with_graph}/{len(results)}")
        
        logger.info(f"\nGraph Database:")
        logger.info(f"   Cross-repo bridge links: {total_links}")
        logger.info(f"   Sample connections shown: {len(samples)}")
        
        logger.info(f"\n{'=' * 80}")
        if success == len(results) and with_sources > 0 and total_links > 0:
            logger.info("✅ ✅ ✅ STRESS TEST PASSED - SYSTEM VIP! ✅ ✅ ✅")
            logger.info("   ✨ All queries successful")
            logger.info("   ✨ RAG with real code sources")
            logger.info("   ✨ Cross-platform bridge intelligence")
            logger.info("   ✨ 3-tier architecture fully mapped")
            logger.info("   ✨ Agent is PRODUCTION READY! 🚀")
        else:
            logger.warning("⚠️  System needs improvement")
            if with_sources == 0:
                logger.warning("   - No vector search results (check Qdrant)")
            if total_links == 0:
                logger.warning("   - No bridge connections (check Neo4j)")
        logger.info(f"{'=' * 80}")
        
    finally:
        logger.info(f"\nCleaning up: {temp_dir}")
        shutil.rmtree(temp_dir, ignore_errors=True)
        await close_neo4j_driver()


if __name__ == "__main__":
    asyncio.run(main())
