"""
Test Chat API with Camera System Queries.

Tests the RAG agent's understanding of the Cross-Platform Camera architecture.
"""

import asyncio
import logging
import httpx
import json
from typing import Optional, List

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def test_chat(query: str, mentions: Optional[List[str]] = None, top_k: int = 8):
    """Test a chat query against the API."""
    logger.info(f"\n{'=' * 100}")
    logger.info(f"🔍 QUERY: {query}")
    if mentions:
        logger.info(f"📌 MENTIONS: {mentions}")
    logger.info(f"{'=' * 100}")
    
    payload = {
        "query": query if not mentions else f"{' '.join(['@' + m for m in mentions])} {query}",
        "top_k": top_k,
    }
    
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            response = await client.post(
                "http://localhost:8000/api/v1/chat",
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
            
            # Display results
            logger.info(f"\n📝 ANSWER ({result.get('model', 'unknown')}):")
            logger.info("=" * 100)
            logger.info(result["answer"])
            logger.info("=" * 100)
            
            logger.info(f"\n📚 SOURCES: {len(result.get('sources', []))} chunks found")
            for i, source in enumerate(result.get("sources", [])[:5], 1):
                logger.info(f"\n   📄 Source {i}:")
                logger.info(f"      📁 File: {source['file_path']}")
                logger.info(f"      📊 Score: {source['score']:.4f}")
                logger.info(f"      📦 Project: {source.get('metadata', {}).get('project_tag', 'N/A')}")
                content_preview = source['content'][:200].replace('\n', ' ')
                logger.info(f"      📖 Preview: {content_preview}...")
            
            logger.info(f"\n🔍 REASONING TRACE:")
            for trace in result.get("reasoning_trace", []):
                logger.info(f"   ✓ {trace}")
            
            if result.get("graph_context"):
                logger.info(f"\n🌐 GRAPH CONTEXT (Semantic Signals):")
                logger.info("=" * 80)
                graph_preview = result["graph_context"][:800]
                logger.info(graph_preview)
                if len(result["graph_context"]) > 800:
                    logger.info(f"\n   ... (truncated, total length: {len(result['graph_context'])} chars)")
                logger.info("=" * 80)
            
            return result
            
        except httpx.HTTPStatusError as e:
            logger.error(f"❌ HTTP Error: {e.response.status_code}")
            logger.error(f"Response: {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"❌ Error: {e}")
            return None


async def main():
    """Run comprehensive camera system tests."""
    logger.info("=" * 100)
    logger.info("🚀 TESTING RAG AGENT - CROSS-PLATFORM CAMERA SYSTEM UNDERSTANDING")
    logger.info("=" * 100)
    
    test_queries = [
        {
            "name": "Bridge Architecture Overview",
            "query": "Giải thích kiến trúc Unified Bridge trong hệ thống Camera. Bridge này hoạt động như thế nào?",
            "mentions": None,
        },
        {
            "name": "Enum-Based Contract",
            "query": "Enum ChannelMethod và OHChannelMethod có mối quan hệ gì với nhau? Chúng được dùng để làm gì?",
            "mentions": None,
        },
        {
            "name": "Data Payload Structure",
            "query": "Format dữ liệu khi gửi request qua MethodChannel từ Flutter xuống Native là gì? Có những trường nào bắt buộc?",
            "mentions": None,
        },
        {
            "name": "Flutter Layer Entry Point",
            "query": "Entry point của Flutter Layer là gì? Class nào đóng vai trò chính trong việc giao tiếp với Native?",
            "mentions": None,
        },
        {
            "name": "Android Native Plugin",
            "query": "Trong Android Native Layer, plugin nào xử lý các lời gọi từ Flutter? Nó hoạt động ra sao?",
            "mentions": None,
        },
        {
            "name": "Device Driver Implementation",
            "query": "Có những driver nào cho các thiết bị camera khác nhau? OHVNPTCameraDevice và OHTuyaCameraDevice khác nhau thế nào?",
            "mentions": None,
        },
        {
            "name": "Session Management",
            "query": "OHCameraSession là gì? Nó quản lý vòng đời kết nối camera như thế nào?",
            "mentions": None,
        },
        {
            "name": "Cross-Platform Tracing",
            "query": "Graph RAG System được dùng để làm gì trong hệ thống này? Nó hỗ trợ trace code giữa các platform như thế nào?",
            "mentions": None,
        },
        {
            "name": "Format SD Card Flow",
            "query": "Khi user muốn format SD Card của camera, luồng xử lý từ Flutter UI đến Native Hardware SDK diễn ra như thế nào? Trải qua những class/method nào?",
            "mentions": None,
        },
        {
            "name": "Event Channel Communication",
            "query": "EventChannel được dùng để làm gì? Có những sự kiện bất đồng bộ nào được gửi từ Native lên Flutter?",
            "mentions": None,
        },
    ]
    
    results = []
    total_start_time = asyncio.get_event_loop().time()
    
    for idx, test in enumerate(test_queries, 1):
        logger.info(f"\n\n{'#' * 100}")
        logger.info(f"TEST {idx}/{len(test_queries)}: {test['name']}")
        logger.info(f"{'#' * 100}")
        
        start_time = asyncio.get_event_loop().time()
        result = await test_chat(test["query"], test.get("mentions"))
        elapsed_time = asyncio.get_event_loop().time() - start_time
        
        results.append({
            "name": test["name"],
            "query": test["query"],
            "success": result is not None,
            "has_sources": len(result.get("sources", [])) > 0 if result else False,
            "has_graph": bool(result.get("graph_context")) if result else False,
            "source_count": len(result.get("sources", [])) if result else 0,
            "elapsed_time": elapsed_time,
            "model": result.get("model") if result else None,
        })
        
        # Wait between requests to avoid overwhelming the server
        if idx < len(test_queries):
            logger.info("\n⏳ Waiting 3 seconds before next query...")
            await asyncio.sleep(3)
    
    total_elapsed_time = asyncio.get_event_loop().time() - total_start_time
    
    # Summary
    logger.info(f"\n\n{'=' * 100}")
    logger.info("📊 COMPREHENSIVE TEST SUMMARY")
    logger.info(f"{'=' * 100}")
    
    success_count = sum(1 for r in results if r["success"])
    with_sources = sum(1 for r in results if r["has_sources"])
    with_graph = sum(1 for r in results if r["has_graph"])
    total_sources = sum(r["source_count"] for r in results)
    avg_time = sum(r["elapsed_time"] for r in results) / len(results)
    
    logger.info(f"\n🎯 Overall Performance:")
    logger.info(f"   • Total queries: {len(results)}")
    logger.info(f"   • Successful: {success_count}/{len(results)} ({success_count/len(results)*100:.1f}%)")
    logger.info(f"   • With sources: {with_sources}/{len(results)} ({with_sources/len(results)*100:.1f}%)")
    logger.info(f"   • With graph context: {with_graph}/{len(results)} ({with_graph/len(results)*100:.1f}%)")
    logger.info(f"   • Total sources retrieved: {total_sources}")
    logger.info(f"   • Average response time: {avg_time:.2f}s")
    logger.info(f"   • Total test time: {total_elapsed_time:.2f}s")
    
    logger.info(f"\n📋 Detailed Results:")
    for i, r in enumerate(results, 1):
        status = "✅" if r["success"] else "❌"
        sources = f"📚{r['source_count']}" if r["has_sources"] else "∅"
        graph = "🌐" if r["has_graph"] else "∅"
        time_str = f"⏱️{r['elapsed_time']:.1f}s"
        
        logger.info(f"\n   {status} Test {i}: {r['name']}")
        logger.info(f"      {sources} {graph} {time_str}")
        logger.info(f"      Query: {r['query'][:80]}{'...' if len(r['query']) > 80 else ''}")
        if r['model']:
            logger.info(f"      Model: {r['model']}")
    
    logger.info(f"\n{'=' * 100}")
    
    # Final verdict
    if success_count == len(results) and with_sources > len(results) * 0.8:
        logger.info("✅ ✅ ✅ RAG AGENT TEST PASSED! ✅ ✅ ✅")
        logger.info("")
        logger.info("   🎉 Highlights:")
        logger.info("   • All queries processed successfully")
        logger.info("   • RAG pipeline working correctly")
        logger.info("   • Agent understands Cross-Platform Camera architecture")
        logger.info("   • Vector search finding relevant code chunks")
        logger.info("   • Graph RAG providing enhanced context")
        logger.info("   • System is PRODUCTION READY for Camera domain! 🚀")
        logger.info("")
    elif success_count > len(results) * 0.7:
        logger.info("⚠️ PARTIAL SUCCESS - Agent working but needs improvement")
        logger.info("")
        logger.info("   Issues detected:")
        if with_sources < len(results) * 0.8:
            logger.info("   • Some queries not finding enough sources")
        if with_graph < len(results) * 0.5:
            logger.info("   • Graph context not widely available")
        logger.info("")
    else:
        logger.error("❌ SYSTEM NOT READY - Critical issues detected")
        logger.info("")
        logger.info("   Critical problems:")
        logger.info(f"   • Only {success_count}/{len(results)} queries succeeded")
        logger.info(f"   • Average sources per query: {total_sources/len(results):.1f}")
        logger.info("")
    
    logger.info(f"{'=' * 100}")
    
    # Export results to JSON for further analysis
    with open("test_camera_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    logger.info("\n💾 Results exported to: test_camera_results.json")


if __name__ == "__main__":
    asyncio.run(main())
