#!/usr/bin/env python3
"""
Test RAG query about Phase 3 implementation.
Ask a complex question that requires understanding of the actual code.
"""

import asyncio
import httpx
import json

API_BASE = "http://localhost:8000"

async def test_rag_query():
    """Test RAG with complex query about Phase 3 implementation."""
    
    # Câu hỏi khoai: cần hiểu code logic thực tế
    query = """
    Trong Phase 3 incremental ingestion engine, hãy giải thích chi tiết:
    
    1. StateManager sử dụng cơ chế gì để đảm bảo thread-safe khi nhiều request cùng update state file?
    2. process_incremental() xử lý file renamed (status R) như thế nào? Code cụ thể là gì?
    3. Fallback logic khi git diff fail (force push) hoạt động ra sao?
    4. Tại sao dùng 2-dot git diff (..) thay vì 3-dot (...)?
    
    Trả lời với code snippets cụ thể từ codebase.
    """
    
    payload = {
        "query": query,
        "top_k": 10  # Tăng lên để lấy nhiều context
    }
    
    print("\n" + "="*70)
    print("🧠 TESTING RAG QUERY - Phase 3 Implementation Knowledge")
    print("="*70)
    print(f"\n📝 Query:\n{query}\n")
    print("⏳ Waiting for RAG response (hybrid search + LLM)...\n")
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.post(
                f"{API_BASE}/api/v1/chat",
                json=payload
            )
            
            result = response.json()
            
            if response.status_code == 200:
                print("="*70)
                print("✅ RAG RESPONSE:")
                print("="*70)
                print(f"\n{result.get('answer', 'No answer')}\n")
                
                # Show sources used
                sources = result.get('sources', [])
                if sources:
                    print("\n" + "="*70)
                    print(f"📚 SOURCES USED ({len(sources)} chunks):")
                    print("="*70)
                    for i, src in enumerate(sources[:5], 1):  # Top 5
                        print(f"\n{i}. File: {src.get('file_path', 'Unknown')}")
                        print(f"   Score: {src.get('score', 0):.4f}")
                        print(f"   Preview: {src.get('content', '')[:100]}...")
                
                return result
            else:
                print(f"❌ Error: {response.status_code}")
                print(f"Response: {result}")
                return None
                
        except Exception as e:
            print(f"❌ Exception: {str(e)}")
            return None

if __name__ == "__main__":
    asyncio.run(test_rag_query())
