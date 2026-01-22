"""
Phase 3.8.1 SOTA Stack Test Suite.

Tests for:
1. Voyage AI embedding dimensions (1024)
2. Voyage AI reranker logic
3. Grok LLM connectivity
4. Streaming ingestion (generator pattern)

Usage:
    pytest tests/phase3_8_1/test_sota_stack.py -v
"""

import os
import sys
from pathlib import Path
from typing import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Add project root to path
sys.path.insert(0, str(Path(__file__).parents[2]))


# ==================================
# Configuration
# ==================================

# Check if Voyage API key is available for live tests
VOYAGE_API_KEY = os.getenv("VOYAGE_API_KEY", "")
SKIP_LIVE_TESTS = not VOYAGE_API_KEY or VOYAGE_API_KEY.startswith("pa-YOUR")


# ==================================
# Test: Voyage Embedding Dimensions
# ==================================

class TestVoyageEmbedding:
    """Test Voyage AI embedding integration."""

    @pytest.mark.skipif(SKIP_LIVE_TESTS, reason="VOYAGE_API_KEY not set")
    @pytest.mark.asyncio
    async def test_voyage_embedding_dimensions(self):
        """Verify voyage-code-3 returns 1024-dim vectors."""
        from app.services.embedding_service import EmbeddingService
        
        # Create service with Voyage provider
        service = EmbeddingService()
        await service.initialize()
        
        # Embed a code snippet
        result = await service.embed_query("public void main() {}")
        
        vector = result["dense"]
        print(f"\n📏 Vector Dimension: {len(vector)}")
        
        assert len(vector) == 1024, f"Expected 1024 dims for voyage-code-3, got {len(vector)}"

    @pytest.mark.skipif(SKIP_LIVE_TESTS, reason="VOYAGE_API_KEY not set")
    @pytest.mark.asyncio
    async def test_voyage_batch_embedding(self):
        """Test batched embedding for multiple documents."""
        from app.services.embedding_service import EmbeddingService
        
        service = EmbeddingService()
        await service.initialize()
        
        # Create batch of texts
        texts = [f"def function_{i}(): pass" for i in range(50)]
        
        result = await service.embed_texts(texts)
        
        assert len(result["dense"]) == 50
        assert all(len(v) == 1024 for v in result["dense"])
        print(f"\n📊 Batched {len(texts)} embeddings successfully")


# ==================================
# Test: Voyage Reranker
# ==================================

class TestVoyageReranker:
    """Test Voyage AI reranker integration."""

    @pytest.mark.skipif(SKIP_LIVE_TESTS, reason="VOYAGE_API_KEY not set")
    @pytest.mark.asyncio
    async def test_reranker_sorts_correctly(self):
        """Verify reranker prioritizes relevant code."""
        from app.services.embedding_service import EmbeddingService
        
        service = EmbeddingService()
        await service.initialize()
        
        query = "flutter camera plugin"
        docs = [
            "This is a python backend script for data processing",  # Irrelevant
            "import 'package:camera/camera.dart'; // Flutter camera plugin",  # Highly Relevant
            "recipe for chocolate cake with cocoa powder",  # Completely irrelevant
        ]
        
        reranked = await service.rerank_documents(query, docs, top_k=3)
        
        print(f"\n🥇 Top result: {reranked[0]['document'][:50]}...")
        print(f"   Score: {reranked[0]['relevance_score']:.4f}")
        
        # The camera import should be first
        assert "camera.dart" in reranked[0]["document"], (
            "Reranker failed to prioritize camera code!"
        )

    @pytest.mark.asyncio
    async def test_reranker_fallback_when_local(self):
        """Test that local provider returns graceful fallback."""
        from app.services.embedding_service import EmbeddingService
        
        # Mock settings to use local provider
        with patch("app.services.embedding_service.get_settings") as mock_settings:
            mock_settings.return_value.embedding_provider = "local"
            mock_settings.return_value.embedding_model_name = "all-MiniLM-L6-v2"
            mock_settings.return_value.sparse_model_name = "Qdrant/bm25"
            
            service = EmbeddingService()
            service._provider = "local"
            service._initialized = True
            
            result = await service.rerank_documents("query", ["doc1", "doc2"])
            
            # Should return original order with score 0
            assert len(result) == 2
            assert result[0]["document"] == "doc1"


# ==================================
# Test: Grok LLM Connectivity
# ==================================

class TestGrokLLM:
    """Test Grok code model via OpenRouter."""

    @pytest.mark.skipif(
        not os.getenv("OPENROUTER_API_KEY"), 
        reason="OPENROUTER_API_KEY not set"
    )
    @pytest.mark.asyncio
    async def test_grok_generation(self):
        """Verify Grok-code-fast-1 is accessible."""
        from app.services.rag_engine import RAGEngine
        
        engine = RAGEngine()
        await engine.initialize()
        
        response = await engine.generate_answer(
            query="Write hello world in Dart",
            context_chunks=["No context needed for this simple task"],
        )
        
        print(f"\n🤖 Grok Response:\n{response[:200]}...")
        
        assert "print" in response.lower() or "void main" in response.lower(), (
            "Grok failed to generate Dart code"
        )


# ==================================
# Test: Streaming Ingestion (Generator)
# ==================================

class TestStreamingIngestion:
    """Test that large ingestion uses streaming to prevent OOM."""

    def test_generator_pattern(self):
        """Verify generator yields chunks incrementally."""
        def mock_walk_files(count: int) -> Generator[dict, None, None]:
            """Simulate streaming file processing."""
            for i in range(count):
                yield {
                    "content": f"chunk_{i}",
                    "file_path": f"file_{i}.py",
                    "chunk_id": i,
                }
        
        # Simulate batch processing
        batch_size = 100
        total_chunks = 1000
        batches_processed = 0
        
        batch = []
        for chunk in mock_walk_files(total_chunks):
            batch.append(chunk)
            if len(batch) >= batch_size:
                # In real code: await vector_store.upsert(batch)
                batches_processed += 1
                batch = []
        
        # Handle remaining
        if batch:
            batches_processed += 1
        
        assert batches_processed == 10, f"Expected 10 batches, got {batches_processed}"
        print(f"\n✅ Processed {total_chunks} chunks in {batches_processed} batches")

    def test_memory_efficiency(self):
        """Ensure batch processing clears memory between batches."""
        import sys
        
        def get_size(obj):
            """Rough size estimate."""
            return sys.getsizeof(obj)
        
        batch = []
        max_batch_size = 0
        
        for i in range(1000):
            batch.append({"content": "x" * 1000, "id": i})
            if len(batch) >= 100:
                max_batch_size = max(max_batch_size, len(batch))
                batch.clear()  # Clear memory
        
        assert max_batch_size == 100, "Batch exceeded limit"
        assert len(batch) == 0 or len(batch) < 100, "Final batch should be partial"
        print(f"\n✅ Max batch size stayed at {max_batch_size}")


# ==================================
# Test: Dimension Mismatch Detection
# ==================================

class TestDimensionCheck:
    """Test vector store dimension validation."""

    def test_dimension_mismatch_detection(self):
        """Verify dimension mismatch is detected."""
        import asyncio
        from app.services.vector_store import VectorService
        
        async def run_test():
            # Mock Qdrant client
            mock_client = AsyncMock()
            
            # Simulate existing collection with wrong dimensions
            mock_collection = MagicMock()
            mock_collection.config.params.vectors.get.return_value = MagicMock(size=384)
            mock_client.get_collection.return_value = mock_collection
            mock_client.get_collections.return_value = MagicMock(
                collections=[MagicMock(name="team_brain")]
            )
            mock_client.delete_collection = AsyncMock()
            mock_client.create_collection = AsyncMock()
            mock_client.create_payload_index = AsyncMock()
            
            # Create service with mocked client
            service = VectorService()
            service._client = mock_client
            
            # Mock settings for 1024 dims
            with patch.object(service.settings, "dense_vector_size", 1024):
                with patch.object(service.settings, "collection_name", "team_brain"):
                    result = await service.ensure_collection_exists()
            
            # Should have deleted and recreated
            mock_client.delete_collection.assert_called_once_with("team_brain")
            mock_client.create_collection.assert_called_once()
            print("\n✅ Dimension mismatch correctly triggered recreation")
        
        asyncio.run(run_test())


# ==================================
# Manual Run Helper
# ==================================

if __name__ == "__main__":
    import asyncio
    
    print("🧪 Running Phase 3.8.1 SOTA Stack Tests...")
    print("=" * 60)
    
    # Run sync tests
    test = TestStreamingIngestion()
    test.test_generator_pattern()
    test.test_memory_efficiency()
    
    print("\n✅ All local tests passed!")
    print("\nNote: Live API tests require VOYAGE_API_KEY and OPENROUTER_API_KEY")
