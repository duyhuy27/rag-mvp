#!/usr/bin/env python3
"""
Test Chat Queries for Signal Architecture Demo.

Tests real-world queries to verify Signal-based RAG is working.
"""

import asyncio
import logging
import httpx

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TEST_QUERIES = [
    {
        "query": "@camera-sdk-flutter Enum ChannelMethod có những signal gì?",
        "expected": ["ChannelMethod", "enum", "signal", "CONNECT", "FORMAT_SD_CARD"]
    },
    {
        "query": "@camera-sdk-flutter Method nào trigger signal GET_FUTURE_VALUE?",
        "expected": ["GET_FUTURE_VALUE", "getFeatureValue", "signal", "TRIGGERS"]
    },
    {
        "query": "@camera-flutter @camera-sdk-flutter Trace flow từ camera-module xuống SDK khi format SD card",
        "expected": ["formatSDCard", "FORMAT_SD_CARD", "signal", "bridge"]
    },
    {
        "query": "Signal NIGHT_MODE được trigger từ method nào?",
        "expected": ["NIGHT_MODE", "setNightMode", "signal"]
    }
]


async def test_chat_query(query: str, expected_keywords: list[str]) -> dict:
    """Test a single chat query."""
    logger.info(f"\n{'='*80}")
    logger.info(f"Query: {query}")
    logger.info(f"{'='*80}")
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.post(
                "http://localhost:8000/api/v1/chat",
                json={"query": query}
            )
            
            if response.status_code != 200:
                logger.error(f"❌ Request failed: {response.status_code}")
                return {
                    "success": False,
                    "query": query,
                    "error": f"HTTP {response.status_code}"
                }
            
            data = response.json()
            answer = data.get("answer", "")
            reasoning = data.get("reasoning_trace", [])
            graph_context = data.get("graph_context")
            
            logger.info(f"\n📝 Answer:")
            logger.info(answer[:500] + "..." if len(answer) > 500 else answer)
            
            logger.info(f"\n🧠 Reasoning Trace:")
            for trace in reasoning:
                logger.info(f"  - {trace}")
            
            if graph_context:
                logger.info(f"\n🌐 Graph Context Found:")
                logger.info(graph_context[:300] + "..." if len(graph_context) > 300 else graph_context)
            else:
                logger.warning(f"\n⚠️  No graph context returned")
            
            # Check if expected keywords appear
            found_keywords = []
            missing_keywords = []
            
            combined_text = (answer + str(reasoning) + str(graph_context)).lower()
            for keyword in expected_keywords:
                if keyword.lower() in combined_text:
                    found_keywords.append(keyword)
                else:
                    missing_keywords.append(keyword)
            
            success = len(found_keywords) >= len(expected_keywords) * 0.6  # 60% threshold
            
            logger.info(f"\n✓ Found keywords: {found_keywords}")
            if missing_keywords:
                logger.warning(f"✗ Missing keywords: {missing_keywords}")
            
            if success:
                logger.info(f"\n✅ TEST PASSED")
            else:
                logger.error(f"\n❌ TEST FAILED - Not enough expected keywords found")
            
            return {
                "success": success,
                "query": query,
                "answer_length": len(answer),
                "has_graph_context": graph_context is not None,
                "found_keywords": found_keywords,
                "missing_keywords": missing_keywords
            }
            
        except Exception as e:
            logger.error(f"❌ Error: {e}", exc_info=True)
            return {
                "success": False,
                "query": query,
                "error": str(e)
            }


async def main():
    """Run all test queries."""
    logger.info("\n" + "=" * 80)
    logger.info("🚀 CHAT QUERY TESTING (Signal Architecture)")
    logger.info("=" * 80)
    
    results = []
    for test in TEST_QUERIES:
        result = await test_chat_query(test["query"], test["expected"])
        results.append(result)
        
        # Small delay between tests
        await asyncio.sleep(2)
    
    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("📊 TEST SUMMARY")
    logger.info("=" * 80)
    
    passed = sum(1 for r in results if r.get("success"))
    total = len(results)
    
    logger.info(f"\nPassed: {passed}/{total}")
    
    for i, result in enumerate(results, 1):
        status = "✅" if result.get("success") else "❌"
        query_preview = result["query"][:60] + "..." if len(result["query"]) > 60 else result["query"]
        logger.info(f"{status} Test {i}: {query_preview}")
        
        if result.get("has_graph_context"):
            logger.info(f"   🌐 Graph context: Yes")
        
        if result.get("found_keywords"):
            logger.info(f"   ✓ Keywords: {', '.join(result['found_keywords'][:3])}")
    
    logger.info("\n" + "=" * 80)
    if passed == total:
        logger.info("🎉 ALL TESTS PASSED!")
    elif passed >= total * 0.75:
        logger.warning("⚠️  MOST TESTS PASSED")
    else:
        logger.error("❌ MULTIPLE TESTS FAILED")
    logger.info("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
