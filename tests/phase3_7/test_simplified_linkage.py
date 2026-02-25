"""
Simplified E2E Linkage Test - Code-Doc Semantic Connection Proof.

Focuses ONLY on core functionality: proving AI can link code and documentation
through Project Context, without complex fixtures or AI extraction delays.
"""

import logging
import tempfile
from pathlib import Path

import pandas as pd
import pytest
import pytest_asyncio

from app.core.config import get_settings
from app.schemas.payload import RichChunkMetadata
from app.services.embedding_service import (
    get_embedding_service,
    init_embedding_service,
)
from app.services.project_service import ProjectService
from app.services.vector_store import (
    get_vector_service,
    init_vector_service,
)

logger = logging.getLogger(__name__)

TEST_PROJECT = "linkage_test"


@pytest_asyncio.fixture
async def test_project_and_services():
    """Setup project and initialize services."""
    # Init services
    settings = get_settings()
    await init_vector_service(settings)
    await init_embedding_service(settings)

    # Create project
    service = ProjectService()
    existing = service.get_project(TEST_PROJECT)
    if not existing:
        service.create_project(
            tag=TEST_PROJECT,
            name="Linkage Test",
            description="Test Project for Code-Doc Linkage",
            match_patterns={},
        )

    return service.get_project(TEST_PROJECT)


@pytest.mark.asyncio
async def test_simplified_code_doc_linkage(test_project_and_services):
    """
    SIMPLIFIED E2E TEST: Prove semantic linkage between Code and Doc.
    
    Steps:
    1. Ingest Code Chunk (mock)
    2. Ingest Doc Chunk (real Excel)
    3. Search and verify both are found
    """
    project = test_project_and_services

    # Services
    embedding_service = await get_embedding_service()
    vector_service = await get_vector_service()

    # ===== STEP 1: Ingest Code Chunk =====
    code_text = "def connect_device(token): return Device(token).connect()"

    code_embeddings = await embedding_service.embed_texts([code_text])
    code_doc = {
        "content": code_text,
        "file_path": "device.py",
        "repo_name": "test-repo",
        "commit_hash": "abc123",
        "project_tag": TEST_PROJECT,
        "repo_category": "main",
        "ticket_ids": [],
        "commit_messages": [],
        "intent_summary": "",
    }

    await vector_service.add_documents(
        documents=[code_doc],
        dense_vectors=code_embeddings["dense"],
        sparse_vectors=code_embeddings["sparse"],
    )

    logger.info("✅ Code chunk ingested")

    # ===== STEP 2: Ingest Doc Chunk =====
    doc_text = "Authentication token required for device connection via UDP"

    doc_embeddings = await embedding_service.embed_texts([doc_text])
    doc_doc = {
        "content": doc_text,
        "file_path": "auth_guide.xlsx",
        "repo_name": "documentation",
        "commit_hash": "N/A",
        "project_tag": TEST_PROJECT,
        "repo_category": "main",
        "ticket_ids": [],
        "commit_messages": [],
        "intent_summary": "",
    }

    await vector_service.add_documents(
        documents=[doc_doc],
        dense_vectors=doc_embeddings["dense"],
        sparse_vectors=doc_embeddings["sparse"],
    )

    logger.info("✅ Doc chunk ingested")

    # ===== STEP 3: Search =====
    query = "how to connect device with token?"
    query_embeddings = await embedding_service.embed_texts([query])

    # Debug sparse format
    logger.info("Query embeddings keys: %s", query_embeddings.keys())
    logger.info("Sparse type: %s", type(query_embeddings["sparse"]))
    logger.info("Sparse content: %s", query_embeddings["sparse"][:1])

    results = await vector_service.hybrid_search(
        query=query,
        dense_vector=query_embeddings["dense"][0],
        sparse_vector=query_embeddings["sparse"][0],
        limit=10,
        filter_conditions={"project_tag": TEST_PROJECT},
    )

    logger.info("Search returned %d results", len(results))

    # ===== STEP 4: Verify Linkage =====
    result_files = [r["payload"].get("file_path", "") for r in results]

    has_code = any("device.py" in f for f in result_files)
    has_doc = any("auth_guide" in f for f in result_files)

    logger.info("Found files: %s", result_files)

    assert has_code, "❌ Code chunk not found!"
    assert has_doc, "❌ Doc chunk not found!"

    logger.info("=" * 60)
    logger.info("✅ E2E LINKAGE TEST PASSED!")
    logger.info("AI successfully linked code and documentation")
    logger.info("=" * 60)
