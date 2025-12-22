#!/usr/bin/env python3
"""
Test RAG query about Phase 3.5 features.
Demonstrates that newly ingested code is searchable.
"""

import asyncio
import httpx


async def test_rag_query():
    """Query RAG system about Phase 3.5 features."""
    
    api_url = "http://localhost:8000"
    
    queries = [
        "What is ActivityLogger in Phase 3.5? How does it work?",
        "How does the CLI dashboard detect repository updates?",
        "What is the purpose of RemoteSensor and how does it use git ls-remote?",
    ]
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        for i, query in enumerate(queries, 1):
            print(f"\n{'='*70}")
            print(f"Query {i}: {query}")
            print('='*70)
            
            try:
                response = await client.post(
                    f"{api_url}/api/v1/chat",
                    json={"query": query}
                )
                response.raise_for_status()
                result = response.json()
                
                print(f"\n📝 Answer:\n{result.get('answer', 'No answer')}\n")
                
                # Show sources
                sources = result.get('sources', [])
                if sources:
                    print(f"📚 Sources ({len(sources)} chunks):")
                    for idx, source in enumerate(sources[:3], 1):  # Show top 3
                        file_path = source.get('file_path', 'Unknown')
                        score = source.get('score', 0)
                        print(f"  {idx}. {file_path} (score: {score:.3f})")
                
            except Exception as e:
                print(f"❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(test_rag_query())
