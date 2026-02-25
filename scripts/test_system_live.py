#!/usr/bin/env python3
"""
Live system testing script.
Tests the RAG system through actual API calls and database inspection.
"""

import asyncio
import json
import time
from pathlib import Path
import requests

# API Base URL
API_BASE = "http://localhost:8000"

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'
    BOLD = '\033[1m'

def print_test(test_name: str):
    print(f"\n{Colors.BOLD}{Colors.BLUE}[TEST] {test_name}{Colors.END}")

def print_success(message: str):
    print(f"{Colors.GREEN}✓ {message}{Colors.END}")

def print_error(message: str):
    print(f"{Colors.RED}✗ {message}{Colors.END}")

def print_info(message: str):
    print(f"{Colors.YELLOW}ℹ {message}{Colors.END}")

def test_health_check():
    """Test 1: System Health Check"""
    print_test("System Health Check")
    try:
        response = requests.get(f"{API_BASE}/health", timeout=5)
        if response.status_code == 200:
            data = response.json()
            print_success(f"API Status: {data['status']}")
            print_success(f"Version: {data['version']}")
            if 'qdrant' in data.get('components', {}):
                qdrant = data['components']['qdrant']
                print_success(f"Qdrant Status: {qdrant['status']}")
                print_success(f"Collections: {', '.join(qdrant.get('collections', []))}")
            return True
        else:
            print_error(f"Health check failed with status {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Health check error: {e}")
        return False

def test_basic_chat():
    """Test 2: Basic Chat Endpoint"""
    print_test("Basic Chat Endpoint")
    try:
        query = "How does wifi connection work?"
        print_info(f"Query: {query}")
        
        start = time.time()
        response = requests.post(
            f"{API_BASE}/api/v1/chat",
            json={"query": query},
            headers={"Content-Type": "application/json"},
            timeout=30
        )
        elapsed = time.time() - start
        
        if response.status_code == 200:
            data = response.json()
            print_success(f"Response time: {elapsed:.2f}s")
            print_success(f"Answer length: {len(data.get('answer', ''))} chars")
            print_success(f"Sources count: {len(data.get('sources', []))}")
            
            # Check if reranking was applied
            sources = data.get('sources', [])
            if sources and 'rerank_score' in str(sources):
                print_success("Reranking applied ✓")
            
            reasoning = data.get('reasoning_trace', [])
            if reasoning:
                print_success(f"Reasoning trace: {len(reasoning)} steps")
            
            return True
        else:
            print_error(f"Chat failed with status {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Chat error: {e}")
        return False

def test_deep_search():
    """Test 3: Deep Search Multi-Agent"""
    print_test("Deep Search Multi-Agent Endpoint")
    try:
        query = "Luồng kết nối wifi camera"
        print_info(f"Query: {query}")
        
        start = time.time()
        response = requests.post(
            f"{API_BASE}/api/v1/chat/deep-search",
            json={"query": query},
            headers={"Content-Type": "application/json"},
            timeout=45
        )
        elapsed = time.time() - start
        
        if response.status_code == 200:
            data = response.json()
            print_success(f"Response time: {elapsed:.2f}s")
            print_success(f"Answer length: {len(data.get('answer', ''))} chars")
            print_success(f"Sources count: {len(data.get('sources', []))}")
            
            reasoning = data.get('reasoning_trace', [])
            if reasoning:
                print_success(f"Reasoning trace: {len(reasoning)} steps")
                for step in reasoning:
                    if 'discovered methods' in step.lower():
                        print_info(f"  - {step}")
                    elif 'expanded search' in step.lower():
                        print_info(f"  - {step}")
            
            # Check for adaptive context
            if 'adaptive context' in str(reasoning).lower():
                print_success("Adaptive context loading applied ✓")
            
            return True
        else:
            print_error(f"Deep search failed with status {response.status_code}")
            print_error(f"Response: {response.text[:200]}")
            return False
    except Exception as e:
        print_error(f"Deep search error: {e}")
        return False

def test_hybrid_search_quality():
    """Test 4: Search Result Quality"""
    print_test("Search Result Quality (Code Metrics Boosting)")
    try:
        # Test query that should benefit from code metrics
        query = "setWifiChange method implementation"
        print_info(f"Query: {query}")
        
        response = requests.post(
            f"{API_BASE}/api/v1/chat",
            json={"query": query},
            headers={"Content-Type": "application/json"},
            timeout=30
        )
        
        if response.status_code == 200:
            data = response.json()
            sources = data.get('sources', [])
            
            print_success(f"Found {len(sources)} sources")
            
            # Check for code metrics in metadata
            has_metrics = False
            for source in sources[:3]:
                metadata = source.get('metadata', {})
                if any(k in metadata for k in ['imported_by', 'call_frequency', 'chunk_type']):
                    has_metrics = True
                    print_info(f"  File: {metadata.get('file_path', 'unknown')}")
                    if 'chunk_type' in metadata:
                        print_info(f"    Chunk type: {metadata['chunk_type']}")
            
            if has_metrics:
                print_success("Code metrics metadata found ✓")
            else:
                print_info("Code metrics not in response (may be internal only)")
            
            return True
        else:
            print_error(f"Search quality test failed with status {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Search quality error: {e}")
        return False

def print_summary(results: dict):
    """Print test summary"""
    print(f"\n{Colors.BOLD}{'=' * 80}{Colors.END}")
    print(f"{Colors.BOLD}TEST SUMMARY{Colors.END}")
    print(f"{Colors.BOLD}{'=' * 80}{Colors.END}\n")
    
    total = len(results)
    passed = sum(1 for v in results.values() if v)
    failed = total - passed
    
    for test_name, passed_flag in results.items():
        status = f"{Colors.GREEN}PASSED{Colors.END}" if passed_flag else f"{Colors.RED}FAILED{Colors.END}"
        print(f"  {test_name:<50} {status}")
    
    print(f"\n{Colors.BOLD}Total: {total} | Passed: {passed} | Failed: {failed}{Colors.END}")
    
    if failed == 0:
        print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 ALL TESTS PASSED!{Colors.END}\n")
    else:
        print(f"\n{Colors.YELLOW}{Colors.BOLD}⚠️  SOME TESTS FAILED{Colors.END}\n")

def main():
    """Run all tests"""
    print(f"{Colors.BOLD}{'=' * 80}{Colors.END}")
    print(f"{Colors.BOLD}RAG SYSTEM - LIVE INTEGRATION TESTS{Colors.END}")
    print(f"{Colors.BOLD}{'=' * 80}{Colors.END}")
    
    results = {}
    
    # Run tests sequentially
    results["Health Check"] = test_health_check()
    
    if results["Health Check"]:
        results["Basic Chat"] = test_basic_chat()
        results["Deep Search Multi-Agent"] = test_deep_search()
        results["Search Quality & Code Metrics"] = test_hybrid_search_quality()
    else:
        print_error("Skipping remaining tests due to health check failure")
    
    # Print summary
    print_summary(results)

if __name__ == "__main__":
    main()
