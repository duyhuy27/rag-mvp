#!/usr/bin/env python3
"""
Test RAG with English query for better matching.
"""

import asyncio
import httpx

API_BASE = "http://localhost:8000"

async def test_rag_english():
    """Test RAG with English query about StateManager."""
    
    query = """
    How does the StateManager class ensure thread-safety when multiple requests 
    update the ingestion_state.json file simultaneously? 
    Show me the specific code implementation.
    """
    
    payload = {
        "query": query,
        "top_k": 10
    }
    
    print("\n" + "="*70)
    print("🧠 RAG QUERY - StateManager Thread Safety")
    print("="*70)
    print(f"\nQuery: {query}\n")
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(f"{API_BASE}/api/v1/chat", json=payload)
        result = response.json()
        
        if response.status_code == 200:
            print("="*70)
            print("✅ ANSWER:")
            print("="*70)
            print(f"\n{result.get('answer')}\n")
            
            # Check sources
            sources = result.get('sources', [])
            print(f"\n📚 Top 5 Sources:")
            for i, src in enumerate(sources[:5], 1):
                print(f"\n{i}. {src.get('file_path')} (score: {src.get('score', 0):.4f})")
                print(f"   Language: {src.get('language')}")
                content_preview = src.get('content', '')[:150].replace('\n', ' ')
                print(f"   Preview: {content_preview}...")
        else:
            print(f"❌ Error: {result}")

if __name__ == "__main__":
    asyncio.run(test_rag_english())
