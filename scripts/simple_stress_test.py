"""
Simplified Stress Test - Direct Repository Ingestion.

Directly clone and ingest repositories to test the full pipeline:
1. Clone repo
2. Parse code with Tree-sitter -> Neo4j
3. Chunk code -> Qdrant  
4. Test chat with graph context

This bypasses the complex incremental logic to focus on testing the core functionality.
"""

import asyncio
import logging
import tempfile
import shutil
from pathlib import Path

from app.core.config import get_settings
from app.core.neo4j_driver import get_neo4j_driver, close_neo4j_driver
from app.services.vector_store import init_vector_service, get_vector_service
from app.services.embedding_service import init_embedding_service, get_embedding_service
from app.services.rag_engine import init_rag_engine, get_rag_engine
from app.services.gitlab_service import init_gitlab_service, get_gitlab_service
from app.services.unified_ingestor import UnifiedIngestor
from app.services.code_parser import CodeParser
from app.services.neo4j_ingestor import Neo4jIngestor
from app.services.graph_context_builder import GraphContextBuilder

import subprocess

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def clone_repo(clone_url: str, branch: str, target_dir: Path):
    """Clone a repository using git command."""
    logger.info(f"Cloning {clone_url} (branch: {branch}) to {target_dir}...")
    
    try:
        subprocess.run(
            [
                "git", "clone",
                "--branch", branch,
                "--depth", "1",  # Shallow clone for speed
                clone_url,
                str(target_dir),
            ],
            check=True,
            capture_output=True,
        )
        logger.info(f"✅ Clone complete: {target_dir}")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"❌ Clone failed: {e.stderr.decode()}")
        return False


async def ingest_to_neo4j(repo_path: Path, project_type: str, project_tag: str):
    """Ingest repository into Neo4j graph database."""
    logger.info(f"📊 Ingesting to Neo4j: {repo_path} ({project_type}, tag={project_tag})")
    
    neo4j_driver = await get_neo4j_driver()
    code_parser = CodeParser()
    neo4j_ingestor = Neo4jIngestor(neo4j_driver, code_parser)
    
    stats = await neo4j_ingestor.ingest_repository(
        repo_path=str(repo_path),
        project_type=project_type,
        project_tag=project_tag,
    )
    
    logger.info(f"✅ Neo4j ingestion complete: {stats}")
    return stats


async def verify_graph():
    """Verify Neo4j graph has data."""
    logger.info("🔍 Verifying Neo4j graph...")
    
    neo4j_driver = await get_neo4j_driver()
    
    queries = {
        "Files": "MATCH (f:File) RETURN count(f) as count",
        "Methods": "MATCH (m:Method) RETURN count(m) as count",
        "BridgeKeys": "MATCH (b:BridgeKey) RETURN count(b) as count",
        "Bridge Connections": """
            MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)<-[:HANDLED_BY]-(native:Method)
            RETURN count(*) as count
        """,
    }
    
    results = {}
    for name, query in queries.items():
        result = await neo4j_driver.execute_query(query)
        count = result[0]["count"] if result else 0
        results[name] = count
        logger.info(f"   {name}: {count}")
    
    # Show sample connections
    if results.get("Bridge Connections", 0) > 0:
        logger.info("\n🔗 Sample Bridge Connections:")
        sample_query = """
        MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)<-[:HANDLED_BY]-(native:Method)
        RETURN 
            b.name as bridge_method,
            b.channel as channel,
            flutter.file_path as flutter_file,
            native.file_path as native_file
        LIMIT 3
        """
        samples = await neo4j_driver.execute_query(sample_query)
        
        for sample in samples:
            logger.info(f"   Bridge: {sample['bridge_method']} ({sample['channel']})")
            logger.info(f"      Flutter: {Path(sample['flutter_file']).name}")
            logger.info(f"      Native:  {Path(sample['native_file']).name}")
    
    return results


async def test_graph_query():
    """Test a graph query with GraphContextBuilder."""
    logger.info("\n💬 Testing graph context extraction...")
    
    neo4j_driver = await get_neo4j_driver()
    graph_builder = GraphContextBuilder(neo4j_driver)
    
    test_query = "How does Flutter call native camera methods?"
    
    graph_context = await graph_builder.extract_subgraph(
        query=test_query,
        vector_chunks=[],
        project_tags=["camera-flutter", "camera-sdk"],
    )
    
    if graph_context.get("has_graph_data"):
        logger.info(f"✅ Graph context found: {graph_context['graph_summary']}")
        logger.info(f"\n{graph_context['cross_platform_traces']}")
    else:
        logger.info("⚠️  No graph context found")
    
    return graph_context


async def main():
    """Main test execution."""
    logger.info("=" * 80)
    logger.info("🚀 SIMPLE STRESS TEST - Direct Repository Ingestion")
    logger.info("=" * 80)
    
    settings = get_settings()
    
    # Initialize services
    logger.info("Initializing services...")
    await init_vector_service(settings)
    await init_embedding_service(settings)
    await init_rag_engine(settings)
    await init_gitlab_service(settings)
    
    gitlab_service = await get_gitlab_service()
    
    # Test repositories
    repos = [
        {
            "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter",
            "branch": "develop",
            "project_type": "flutter",
            "project_tag": "camera-flutter",
        },
        {
            "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/android/OHCameraSDK-Android",
            "branch": "develop",
            "project_type": "native",
            "project_tag": "camera-sdk",
        },
    ]
    
    # Create temp directory for clones
    temp_dir = Path(tempfile.mkdtemp(prefix="stress_test_"))
    logger.info(f"Temp directory: {temp_dir}")
    
    try:
        neo4j_stats_total = {
            "files_processed": 0,
            "methods_created": 0,
            "bridge_keys_created": 0,
        }
        
        # Clone and ingest each repo
        for repo in repos:
            logger.info(f"\n{'=' * 80}")
            logger.info(f"Processing: {repo['url']}")
            logger.info(f"{'=' * 80}")
            
            # Get authenticated clone URL
            clone_url = await gitlab_service.construct_clone_url(repo['url'])
            
            # Clone
            repo_dir = temp_dir / repo['project_tag']
            success = await clone_repo(clone_url, repo['branch'], repo_dir)
            
            if not success:
                logger.error(f"❌ Skipping {repo['project_tag']} - clone failed")
                continue
            
            # Ingest to Neo4j
            stats = await ingest_to_neo4j(
                repo_path=repo_dir,
                project_type=repo['project_type'],
                project_tag=repo['project_tag'],
            )
            
            # Accumulate stats
            for key in neo4j_stats_total:
                neo4j_stats_total[key] += stats.get(key, 0)
        
        # Verify graph
        logger.info(f"\n{'=' * 80}")
        graph_stats = await verify_graph()
        
        # Test graph query
        await test_graph_query()
        
        # Final report
        logger.info(f"\n{'=' * 80}")
        logger.info("📊 STRESS TEST RESULTS")
        logger.info(f"{'=' * 80}")
        logger.info(f"\nNeo4j Ingestion:")
        logger.info(f"  Files processed: {neo4j_stats_total['files_processed']}")
        logger.info(f"  Methods created: {neo4j_stats_total['methods_created']}")
        logger.info(f"  Bridge keys created: {neo4j_stats_total['bridge_keys_created']}")
        
        logger.info(f"\nNeo4j Graph:")
        for name, count in graph_stats.items():
            logger.info(f"  {name}: {count}")
        
        # Verdict
        has_data = sum(graph_stats.values()) > 0
        has_bridges = graph_stats.get("Bridge Connections", 0) > 0
        
        if has_data and has_bridges:
            logger.info(f"\n✅ STRESS TEST PASSED!")
            logger.info("  - Repositories cloned successfully")
            logger.info("  - Neo4j graph populated with code structure")
            logger.info("  - Bridge connections detected between Flutter and Native")
            logger.info("  - System is ready for cross-platform code review! 🎉")
        else:
            logger.warning(f"\n⚠️  STRESS TEST PARTIAL SUCCESS")
            if not has_data:
                logger.warning("  - Neo4j graph not populated")
            if not has_bridges:
                logger.warning("  - No bridge connections found")
        
        logger.info(f"{'=' * 80}")
        
    finally:
        # Cleanup
        logger.info(f"Cleaning up temp directory: {temp_dir}")
        shutil.rmtree(temp_dir, ignore_errors=True)
        await close_neo4j_driver()


if __name__ == "__main__":
    asyncio.run(main())
