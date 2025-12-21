#!/usr/bin/env python3
"""Test RAG query with ingested data."""

import asyncio
import httpx
import json


async def test_rag_query():
    """Test chat endpoint with camera module questions."""
    
    queries = [
        "What is the camera module project about?",
        "How does the Flutter camera module work?",
        "What files are in the camera module repository?",
    ]
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        for query in queries:
            print(f"\n{'='*60}")
            print(f"Q: {query}")
            print(f"{'='*60}")
            
            try:
                response = await client.post(
                    "http://localhost:8000/api/v1/chat",
                    json={"message": query}
                )
                
                if response.status_code == 200:
                    data = response.json()
                    print(f"\nAnswer: {data.get('response', 'N/A')}")
                    
                    if 'sources' in data:
                        print(f"\nSources ({len(data['sources'])} chunks):")
                        for src in data['sources'][:3]:  # Show top 3
                            print(f"  - {src.get('file_path', 'N/A')} (score: {src.get('score', 0):.3f})")
                else:
                    print(f"Error: {response.status_code}")
                    print(response.text[:200])
                    
            except Exception as e:
                print(f"Error: {e}")
            
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(test_rag_query())
