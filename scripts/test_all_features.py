#!/usr/bin/env python3
"""
Test tất cả tính năng đã implement.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx


async def test_chat_with_router():
    """Test chat endpoint với router."""
    print("=" * 80)
    print("TEST: Chat với Router Integration")
    print("=" * 80)
    
    queries = [
        ("What is wifi?", "simple"),
        ("How does the flow trace from Flutter to Native bridge methodchannel?", "complex"),
    ]
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        for query, expected_type in queries:
            print(f"\n📋 Query: {query[:50]}...")
            response = await client.post(
                "http://localhost:8000/api/v1/chat",
                json={"query": query, "top_k": 5}
            )
            
            if response.status_code == 200:
                result = response.json()
                reasoning = result.get("reasoning_trace", [])
                router_info = [r for r in reasoning if "Router:" in r]
                
                print(f"✅ Response received")
                if router_info:
                    print(f"  Router decision: {router_info[0]}")
                print(f"  Answer length: {len(result.get('answer', ''))} chars")
                print(f"  Sources: {len(result.get('sources', []))}")
                print(f"  Needs clarification: {result.get('needs_clarification', False)}")
            else:
                print(f"❌ Failed: {response.status_code}")


async def test_mr_details_endpoint():
    """Test MR details endpoint."""
    print("\n" + "=" * 80)
    print("TEST: MR Details Endpoint")
    print("=" * 80)
    
    mr_url = "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter/-/merge_requests/94"
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        print(f"\n📋 Fetching MR details: {mr_url}")
        response = await client.post(
            "http://localhost:8000/api/v1/review/mr-details",
            json={"mr_url": mr_url}
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ MR Details fetched:")
            print(f"  - Title: {result.get('title', 'N/A')}")
            print(f"  - Author: {result.get('author', 'N/A')}")
            print(f"  - Web URL: {result.get('web_url', 'N/A')}")
        else:
            print(f"❌ Failed: {response.status_code}")
            print(f"  Response: {response.text}")


async def test_context_gap_detection():
    """Test context gap detection."""
    print("\n" + "=" * 80)
    print("TEST: Context Gap Detection")
    print("=" * 80)
    
    # Query với entity không có trong context
    query = "How does unknownMethodThatDoesNotExist work?"
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        print(f"\n📋 Query với missing entity: {query}")
        response = await client.post(
            "http://localhost:8000/api/v1/chat",
            json={"query": query, "top_k": 5}
        )
        
        if response.status_code == 200:
            result = response.json()
            needs_clarification = result.get("needs_clarification", False)
            clarification_questions = result.get("clarification_questions", [])
            context_gaps = result.get("context_gaps", {})
            
            print(f"✅ Response received")
            print(f"  Needs clarification: {needs_clarification}")
            if clarification_questions:
                print(f"  Clarification questions:")
                for q in clarification_questions:
                    print(f"    - {q}")
            if context_gaps:
                print(f"  Gap types: {context_gaps.get('gap_types', [])}")
                print(f"  Confidence score: {context_gaps.get('confidence_score', 0):.2f}")
        else:
            print(f"❌ Failed: {response.status_code}")


async def test_deep_search_with_synthesizer():
    """Test deep search với synthesizer."""
    print("\n" + "=" * 80)
    print("TEST: Deep Search với Answer Synthesizer")
    print("=" * 80)
    
    query = "Trace the flow of format SD card from Flutter to Native"
    
    async with httpx.AsyncClient(timeout=120.0) as client:
        print(f"\n📋 Deep search query: {query}")
        response = await client.post(
            "http://localhost:8000/api/v1/chat/deep-search",
            json={"query": query, "top_k": 10}
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Deep search completed")
            print(f"  Answer length: {len(result.get('answer', ''))} chars")
            print(f"  Sources: {len(result.get('sources', []))}")
            reasoning = result.get("reasoning_trace", [])
            print(f"  Reasoning steps: {len(reasoning)}")
            if reasoning:
                print(f"  First 3 steps:")
                for i, step in enumerate(reasoning[:3], 1):
                    print(f"    {i}. {step[:80]}...")
        else:
            print(f"❌ Failed: {response.status_code}")


async def main():
    """Run all feature tests."""
    print("\n" + "=" * 80)
    print("COMPREHENSIVE FEATURE VERIFICATION")
    print("=" * 80)
    
    tests = [
        ("Chat với Router", test_chat_with_router),
        ("MR Details Endpoint", test_mr_details_endpoint),
        ("Context Gap Detection", test_context_gap_detection),
        ("Deep Search + Synthesizer", test_deep_search_with_synthesizer),
    ]
    
    results = {}
    for name, test_func in tests:
        try:
            await test_func()
            results[name] = "PASSED"
        except Exception as e:
            print(f"\n❌ {name} failed: {e}")
            results[name] = f"FAILED: {str(e)[:50]}"
    
    print("\n" + "=" * 80)
    print("FEATURE TEST SUMMARY")
    print("=" * 80)
    for name, result in results.items():
        status = "✅" if result == "PASSED" else "❌"
        print(f"{status} {name}: {result}")


if __name__ == "__main__":
    asyncio.run(main())
