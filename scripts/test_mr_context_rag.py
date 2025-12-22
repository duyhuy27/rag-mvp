#!/usr/bin/env python3
"""
Test RAG with MR context - verify semantic matching works.
"""

import asyncio
import httpx


async def test_rag_with_mr_context():
    """Query RAG about MR #4 feature."""
    
    api_url = "http://localhost:8000"
    
    queries = [
        "What MR added dashboard MR details feature?",
        "How does the dashboard display GitLab MR information?",
        "What files were changed in the dashboard MR details feature?",
        "Tell me about MR !4",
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
                
                # Show sources with metadata
                sources = result.get('sources', [])
                if sources:
                    print(f"📚 Sources ({len(sources)} chunks):")
                    for idx, source in enumerate(sources[:3], 1):
                        file_path = source.get('file_path', 'Unknown')
                        score = source.get('score', 0)
                        metadata = source.get('metadata', {})
                        context = metadata.get('context_description', 'N/A')
                        
                        print(f"  {idx}. {file_path} (score: {score:.3f})")
                        print(f"     Context: {context}")
                
            except Exception as e:
                print(f"❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(test_rag_with_mr_context())
