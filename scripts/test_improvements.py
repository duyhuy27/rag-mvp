#!/usr/bin/env python3
"""
Test Improvements After Fixes.

Tests the 3 main issues that were fixed:
1. Issue 1: Deep implementation analysis (parameter transformations, timeouts, error handling)
2. Issue 2: Multiple implementation recognition (Tuya vs VNPT)
3. Issue 3.1: Graph RAG integration in deep-search
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

import httpx

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

BASE_URL = "http://localhost:8000"


async def test_chat_endpoint(query: str, endpoint: str = "/chat"):
    """Test chat endpoint with a query."""
    logger.info(f"\n{'=' * 80}")
    logger.info(f"Testing {endpoint}")
    logger.info(f"Query: {query}")
    logger.info("=" * 80)
    
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            response = await client.post(
                f"{BASE_URL}{endpoint}",
                json={
                    "query": query,
                    "top_k": 10,
                },
            )
            response.raise_for_status()
            result = response.json()
            
            # Print results
            logger.info(f"\n✅ Response received!")
            logger.info(f"Model: {result.get('model')}")
            logger.info(f"\nAnswer:\n{result.get('answer')}")
            
            # Print reasoning trace
            reasoning = result.get("reasoning_trace", [])
            if reasoning:
                logger.info(f"\n📊 Reasoning Trace:")
                for step in reasoning:
                    logger.info(f"  {step}")
            
            # Print graph context
            graph_context = result.get("graph_context")
            if graph_context:
                logger.info(f"\n🧠 Graph Context:\n{graph_context}")
            
            # Print sources
            sources = result.get("sources", [])
            logger.info(f"\n📚 Sources ({len(sources)}):")
            for i, source in enumerate(sources[:5], 1):
                logger.info(f"  {i}. {source.get('file_path')} (score: {source.get('score', 0):.3f})")
            
            return result
            
        except httpx.HTTPStatusError as e:
            logger.error(f"❌ HTTP Error: {e.response.status_code}")
            logger.error(f"Response: {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"❌ Error: {e}")
            return None


async def main():
    """Run improvement tests."""
    logger.info("🧪 Testing improvements after fixes")
    logger.info("=" * 80)
    
    # Test queries designed to trigger the issues that were fixed
    test_cases = [
        {
            "name": "Issue 1 & 2: Deep implementation analysis + Multiple implementations",
            "query": "@camera-sdk Phân tích chi tiết luồng setWifi, bao gồm parameter transformations, timeout mechanisms, error handling. Có bao nhiêu implementations?",
            "endpoints": ["/chat", "/chat/deep-search"],
            "expected_improvements": [
                "Should extract parameter transformations (keepConnect ? 0 : 1)",
                "Should mention timeout mechanisms (awaitCommandSetTimeOut)",
                "Should mention error handling (validateValue)",
                "Should recognize 2 implementations: Tuya vs VNPT",
            ],
        },
        {
            "name": "Issue 3.1: Graph RAG in deep-search",
            "query": "@camera-sdk Tìm tất cả methods liên quan đến wifi configuration và bridge connections",
            "endpoints": ["/chat/deep-search"],
            "expected_improvements": [
                "Deep-search should now include Graph RAG context",
                "Should show semantic signals from Neo4j",
                "Should show cross-platform traces",
                "Reasoning trace should include graph data",
            ],
        },
        {
            "name": "Multi-agent reasoning trace",
            "query": "@camera-sdk How does the camera connection workflow work?",
            "endpoints": ["/chat/deep-search"],
            "expected_improvements": [
                "Should show detailed agent node execution",
                "Should show Query Analyzer output",
                "Should show Entity Extractor results",
                "Should show Expansion Search details",
            ],
        },
    ]
    
    for i, test_case in enumerate(test_cases, 1):
        logger.info(f"\n\n{'#' * 80}")
        logger.info(f"Test Case {i}: {test_case['name']}")
        logger.info(f"{'#' * 80}")
        logger.info(f"\nExpected improvements:")
        for improvement in test_case["expected_improvements"]:
            logger.info(f"  ✓ {improvement}")
        
        for endpoint in test_case["endpoints"]:
            await test_chat_endpoint(test_case["query"], endpoint)
            await asyncio.sleep(2)  # Brief pause between requests
    
    logger.info("\n\n" + "=" * 80)
    logger.info("✅ All tests completed!")
    logger.info("=" * 80)
    logger.info("\nPlease review the answers above to verify:")
    logger.info("1. Deep implementation details are extracted (not generic)")
    logger.info("2. Multiple implementations are recognized and compared")
    logger.info("3. Graph RAG is integrated in deep-search")
    logger.info("4. Multi-agent reasoning traces are detailed")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n⚠️ Interrupted by user")
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}", exc_info=True)
        sys.exit(1)
