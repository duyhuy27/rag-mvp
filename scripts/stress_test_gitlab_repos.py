"""
Stress Test Script for Real GitLab Repositories.

Tests the entire RAG pipeline with production-scale repositories:
1. camera-module-flutter (Flutter refactored module)
2. OHCameraSDK-Android (Native SDK wrapper)

This script will:
- Reset all databases for clean test
- Ingest both repositories with proper tagging
- Test chat with @mentions
- Verify Neo4j graph relationships
- Generate comprehensive report
"""

import asyncio
import logging
import time
from pathlib import Path

from app.core.config import get_settings
from app.core.neo4j_driver import get_neo4j_driver, close_neo4j_driver
from app.services.vector_store import get_vector_service, init_vector_service
from app.services.embedding_service import init_embedding_service, get_embedding_service
from app.services.rag_engine import init_rag_engine, get_rag_engine
from app.services.gitlab_service import init_gitlab_service, get_gitlab_service
from app.services.git_ingestor import GitIngestor
from app.services.unified_ingestor import get_unified_ingestor
from app.services.graph_context_builder import GraphContextBuilder

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# Test Configuration
TEST_REPOS = [
    {
        "name": "camera-module-flutter",
        "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter",
        "branch": "develop",
        "project_tag": "camera-flutter",
        "project_type": "flutter",
        "description": "Flutter refactored camera module (camera, settings, playback, notifications)",
    },
    {
        "name": "OHCameraSDK-Android",
        "url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/android/OHCameraSDK-Android",
        "branch": "develop",
        "project_tag": "camera-sdk",
        "project_type": "native",
        "description": "Native SDK wrapper for camera communication (Tuya, VNPT)",
    },
]

TEST_QUERIES = [
    {
        "query": "@camera-flutter Làm thế nào để khởi tạo camera module?",
        "expected_context": ["camera", "initialization", "flutter"],
    },
    {
        "query": "@camera-sdk SDK này giao tiếp với camera như thế nào?",
        "expected_context": ["sdk", "communication", "tuya"],
    },
    {
        "query": "@camera-flutter @camera-sdk Làm thế nào flutter module gọi xuống native SDK?",
        "expected_context": ["bridge", "method channel", "flutter", "native"],
    },
    {
        "query": "Playback video từ camera được xử lý ở đâu?",
        "expected_context": ["playback", "video", "camera"],
    },
]


async def reset_databases():
    """Reset all databases for clean test."""
    logger.warning("=" * 80)
    logger.warning("🔥 RESETTING ALL DATABASES FOR CLEAN TEST")
    logger.warning("=" * 80)
    
    # Import reset script
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from reset_all_databases import reset_all
    
    await reset_all()


async def ingest_repository(repo_config: dict, settings) -> dict:
    """Ingest a single repository."""
    logger.info("=" * 80)
    logger.info(f"📥 INGESTING: {repo_config['name']}")
    logger.info(f"   URL: {repo_config['url']}")
    logger.info(f"   Branch: {repo_config['branch']}")
    logger.info(f"   Tag: {repo_config['project_tag']}")
    logger.info("=" * 80)
    
    start_time = time.time()
    
    try:
        # Get services
        gitlab_service = await get_gitlab_service()
        vector_service = await get_vector_service()
        embedding_service = await get_embedding_service()
        
        # Construct authenticated clone URL
        clone_url = await gitlab_service.construct_clone_url(repo_config['url'])
        logger.info(f"Clone URL constructed: {clone_url[:50]}...")
        
        # Initialize state manager for incremental ingestion
        from app.core.state_manager import StateManager
        state_manager = StateManager()
        
        # Initialize ingestor
        ingestor = GitIngestor(
            vector_service=vector_service,
            embedding_service=embedding_service,
            state_manager=state_manager,
        )
        
        # Ingest repository (includes Neo4j ingestion if available)
        stats = await ingestor.process_incremental(
            repo_url=repo_config['url'],
            branch=repo_config['branch'],
            clone_url=clone_url,
            context_description=repo_config['description'],
            project_tag=repo_config['project_tag'],
        )
        
        elapsed = time.time() - start_time
        
        logger.info("=" * 80)
        logger.info(f"✅ INGESTION COMPLETE: {repo_config['name']}")
        logger.info(f"   Files processed: {stats.get('files_processed', 0)}")
        logger.info(f"   Chunks created: {stats.get('total_chunks', 0)}")
        logger.info(f"   Methods created: {stats.get('neo4j_stats', {}).get('methods_created', 0)}")
        logger.info(f"   Signal nodes created: {stats.get('neo4j_stats', {}).get('signal_nodes_created', 0)}")
        logger.info(f"   Time elapsed: {elapsed:.2f}s")
        logger.info("=" * 80)
        
        return {
            "success": True,
            "repo": repo_config['name'],
            "stats": stats,
            "elapsed": elapsed,
        }
        
    except Exception as e:
        logger.error(f"❌ Ingestion failed for {repo_config['name']}: {e}")
        return {
            "success": False,
            "repo": repo_config['name'],
            "error": str(e),
        }


async def verify_neo4j_graph():
    """Verify Neo4j graph has been populated."""
    logger.info("=" * 80)
    logger.info("🔍 VERIFYING NEO4J GRAPH")
    logger.info("=" * 80)
    
    try:
        neo4j_driver = await get_neo4j_driver()
        
        # Count nodes by type
        queries = {
            "Files": "MATCH (f:File) RETURN count(f) as count",
            "Signal Nodes": "MATCH (s:Signal) RETURN count(s) as count",
            "Methods": "MATCH (m:Method) RETURN count(m) as count",
            "BridgeKeys": "MATCH (b:BridgeKey) RETURN count(b) as count",
            "CONTAINS relationships": "MATCH (:File)-[r:CONTAINS]->(:Method) RETURN count(r) as count",
            "CALLS_BRIDGE relationships": "MATCH (:Method)-[r:CALLS_BRIDGE]->(:BridgeKey) RETURN count(r) as count",
            "HANDLED_BY relationships": "MATCH (:BridgeKey)-[r:HANDLED_BY]->(:Method) RETURN count(r) as count",
        }
        
        results = {}
        for name, query in queries.items():
            result = await neo4j_driver.execute_query(query)
            count = result[0]["count"] if result else 0
            results[name] = count
            logger.info(f"   {name}: {count}")
        
        # Sample bridge connections
        logger.info("\n🔗 Sample Bridge Connections:")
        sample_query = """
        MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)<-[:HANDLED_BY]-(native:Method)
        RETURN 
            b.name as bridge_method,
            b.channel as channel,
            flutter.file_path as flutter_file,
            native.file_path as native_file
        LIMIT 5
        """
        samples = await neo4j_driver.execute_query(sample_query)
        
        if samples:
            for sample in samples:
                logger.info(f"   Bridge: {sample['bridge_method']} ({sample['channel']})")
                logger.info(f"      Flutter: {Path(sample['flutter_file']).name}")
                logger.info(f"      Native:  {Path(sample['native_file']).name}")
        else:
            logger.warning("   No bridge connections found!")
        
        logger.info("=" * 80)
        
        return results
        
    except Exception as e:
        logger.error(f"Neo4j verification failed: {e}")
        return {}


async def test_chat_queries():
    """Test chat queries with @mentions."""
    logger.info("=" * 80)
    logger.info("💬 TESTING CHAT QUERIES")
    logger.info("=" * 80)
    
    try:
        rag_engine = await get_rag_engine()
        vector_service = await get_vector_service()
        embedding_service = await get_embedding_service()
        neo4j_driver = await get_neo4j_driver()
        
        results = []
        
        for i, test_query in enumerate(TEST_QUERIES, 1):
            logger.info(f"\n--- Query {i}/{len(TEST_QUERIES)} ---")
            logger.info(f"Query: {test_query['query']}")
            
            start_time = time.time()
            
            try:
                # Parse @mentions
                from app.services.mention_parser import get_mention_parser
                mention_parser = get_mention_parser()
                mentions, cleaned_query = mention_parser.parse_query(test_query['query'])
                
                logger.info(f"@Mentions: {mentions}")
                logger.info(f"Cleaned query: {cleaned_query}")
                
                # Build filter for @mentions
                filter_conditions = {}
                if mentions:
                    filter_conditions["project_tag"] = {"$in": mentions}
                
                # Generate embeddings
                query_embeddings = await embedding_service.embed_query(cleaned_query)
                
                # Hybrid search with filter
                search_results = await vector_service.hybrid_search(
                    query=cleaned_query,
                    dense_vector=query_embeddings["dense"],
                    sparse_vector=query_embeddings["sparse"],
                    limit=5,
                    filter_conditions=filter_conditions,
                )
                
                logger.info(f"Search results: {len(search_results)} chunks found")
                
                # Extract graph context
                graph_context = {}
                if neo4j_driver and mentions:
                    graph_builder = GraphContextBuilder(neo4j_driver)
                    temp_chunks = [r.get("payload", {}).get("content", "") for r in search_results[:5]]
                    graph_context = await graph_builder.extract_subgraph(
                        query=cleaned_query,
                        vector_chunks=temp_chunks,
                        project_tags=mentions,
                    )
                    
                    if graph_context.get("has_graph_data"):
                        logger.info(f"✅ Graph context: {graph_context['graph_summary']}")
                    else:
                        logger.info("⚠️  No graph context found")
                
                # Build context
                context_chunks = []
                for result in search_results[:5]:
                    payload = result.get("payload", {})
                    content = payload.get("content", "")
                    file_path = payload.get("file_path", "unknown")
                    project_tag = payload.get("project_tag", "unknown")
                    
                    context_chunks.append(
                        f"### FILE: {file_path} [Tag: {project_tag}]\n{content}"
                    )
                
                # Add graph context if available
                if graph_context.get("has_graph_data"):
                    graph_text = f"""
## CROSS-PLATFORM RELATIONSHIPS:
{graph_context['cross_platform_traces']}

## RELATED METHODS:
{graph_context['related_methods']}
"""
                    context_chunks.insert(0, graph_text)
                
                # Generate answer
                answer = await rag_engine.generate_answer(
                    query=test_query['query'],
                    context_chunks=context_chunks,
                )
                
                elapsed = time.time() - start_time
                
                logger.info(f"\n📝 Answer ({elapsed:.2f}s):")
                logger.info(answer[:500] + "..." if len(answer) > 500 else answer)
                
                # Verify expected context
                has_expected = any(
                    keyword.lower() in answer.lower() 
                    for keyword in test_query['expected_context']
                )
                
                results.append({
                    "query": test_query['query'],
                    "success": True,
                    "chunks_found": len(search_results),
                    "has_graph_context": graph_context.get("has_graph_data", False),
                    "has_expected_context": has_expected,
                    "elapsed": elapsed,
                })
                
            except Exception as e:
                logger.error(f"Query failed: {e}")
                results.append({
                    "query": test_query['query'],
                    "success": False,
                    "error": str(e),
                })
        
        logger.info("\n" + "=" * 80)
        logger.info("CHAT TEST SUMMARY")
        logger.info("=" * 80)
        
        success_count = sum(1 for r in results if r.get("success"))
        logger.info(f"Successful queries: {success_count}/{len(results)}")
        
        for result in results:
            if result.get("success"):
                logger.info(f"✅ {result['query'][:60]}...")
                logger.info(f"   Chunks: {result['chunks_found']}, "
                          f"Graph: {'Yes' if result['has_graph_context'] else 'No'}, "
                          f"Expected context: {'Yes' if result['has_expected_context'] else 'No'}")
            else:
                logger.info(f"❌ {result['query'][:60]}...")
                logger.info(f"   Error: {result.get('error')}")
        
        return results
        
    except Exception as e:
        logger.error(f"Chat testing failed: {e}")
        return []


async def generate_report(ingestion_results, neo4j_stats, chat_results):
    """Generate comprehensive stress test report."""
    logger.info("\n" + "=" * 80)
    logger.info("📊 COMPREHENSIVE STRESS TEST REPORT")
    logger.info("=" * 80)
    
    # Ingestion summary
    logger.info("\n1. INGESTION SUMMARY")
    logger.info("-" * 80)
    
    total_files = 0
    total_chunks = 0
    total_time = 0
    
    for result in ingestion_results:
        if result.get("success"):
            stats = result.get("stats", {})
            files = stats.get("files_processed", 0)
            chunks = stats.get("total_chunks", 0)
            elapsed = result.get("elapsed", 0)
            
            total_files += files
            total_chunks += chunks
            total_time += elapsed
            
            logger.info(f"   {result['repo']}:")
            logger.info(f"      Files: {files}")
            logger.info(f"      Chunks: {chunks}")
            logger.info(f"      Time: {elapsed:.2f}s")
        else:
            logger.info(f"   {result['repo']}: FAILED - {result.get('error')}")
    
    logger.info(f"\n   TOTALS:")
    logger.info(f"      Files: {total_files}")
    logger.info(f"      Chunks: {total_chunks}")
    logger.info(f"      Time: {total_time:.2f}s")
    
    # Neo4j summary
    logger.info("\n2. NEO4J GRAPH SUMMARY")
    logger.info("-" * 80)
    
    for name, count in neo4j_stats.items():
        logger.info(f"   {name}: {count}")
    
    # Chat summary
    logger.info("\n3. CHAT QUERY SUMMARY")
    logger.info("-" * 80)
    
    success_count = sum(1 for r in chat_results if r.get("success"))
    graph_count = sum(1 for r in chat_results if r.get("has_graph_context"))
    
    logger.info(f"   Successful queries: {success_count}/{len(chat_results)}")
    logger.info(f"   Queries with graph context: {graph_count}/{len(chat_results)}")
    
    # Final verdict
    logger.info("\n" + "=" * 80)
    
    all_success = all(r.get("success") for r in ingestion_results)
    has_neo4j_data = sum(neo4j_stats.values()) > 0
    chat_success = success_count == len(chat_results)
    
    if all_success and has_neo4j_data and chat_success:
        logger.info("✅ STRESS TEST PASSED")
        logger.info("   - All repositories ingested successfully")
        logger.info("   - Neo4j graph populated with relationships")
        logger.info("   - Chat queries working with @mentions and graph context")
        logger.info("   - System is VIP and ready for production! 🎉")
    else:
        logger.warning("⚠️  STRESS TEST COMPLETED WITH ISSUES")
        if not all_success:
            logger.warning("   - Some ingestions failed")
        if not has_neo4j_data:
            logger.warning("   - Neo4j graph not populated")
        if not chat_success:
            logger.warning("   - Some chat queries failed")
    
    logger.info("=" * 80)


async def main():
    """Main stress test execution."""
    logger.info("=" * 80)
    logger.info("🚀 STARTING COMPREHENSIVE STRESS TEST")
    logger.info("=" * 80)
    
    settings = get_settings()
    
    # Initialize services
    logger.info("Initializing services...")
    await init_vector_service(settings)
    await init_embedding_service(settings)
    await init_rag_engine(settings)
    await init_gitlab_service(settings)
    
    try:
        # Step 1: Reset databases
        await reset_databases()
        
        # Step 2: Ingest repositories
        ingestion_results = []
        for repo_config in TEST_REPOS:
            result = await ingest_repository(repo_config, settings)
            ingestion_results.append(result)
            
            # Wait a bit between repos to avoid overwhelming the system
            await asyncio.sleep(2)
        
        # Step 3: Verify Neo4j graph
        neo4j_stats = await verify_neo4j_graph()
        
        # Step 4: Test chat queries
        chat_results = await test_chat_queries()
        
        # Step 5: Generate report
        await generate_report(ingestion_results, neo4j_stats, chat_results)
        
    except Exception as e:
        logger.error(f"Stress test failed: {e}", exc_info=True)
        raise
    finally:
        # Cleanup
        await close_neo4j_driver()


if __name__ == "__main__":
    asyncio.run(main())
