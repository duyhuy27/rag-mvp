"""
Phase 3.7.2b E2E Verification - Code-Doc Semantic Linkage Test.

Critical test to prove AI can discover relationships between:
- Code chunks (from Git ingestion)
- Documentation chunks (from PDF/Excel ingestion)

Both linked via Project Context (project_tag).
"""

import logging
import uuid
from pathlib import Path

import pytest
import pytest_asyncio

from app.schemas.payload import RichChunkMetadata
from app.services.doc_ingestor import DocIngestor
from app.services.embedding_service import get_embedding_service
from app.services.project_service import ProjectService
from app.services.vector_store import get_vector_service

logger = logging.getLogger(__name__)

TEST_PROJECT_TAG = "smarthome_test_e2e"


@pytest_asyncio.fixture
async def setup_test_project():
    """Create a test project for E2E verification."""
    # Initialize services first (function-scoped to avoid event loop issues)
    from app.core.config import get_settings
    from app.services.embedding_service import init_embedding_service
    from app.services.vector_store import init_vector_service

    settings = get_settings()
    await init_vector_service(settings)
    await init_embedding_service(settings)

    # Create/get project
    service = ProjectService()
    existing = service.get_project(TEST_PROJECT_TAG)
    if existing:
        logger.info("Using existing test project: %s", TEST_PROJECT_TAG)
        return existing

    project = service.create_project(
        tag=TEST_PROJECT_TAG,
        name="Smart Home E2E Test",
        description="IoT device management system with Tuya integration",
        match_patterns={"git": ["smarthome-test"], "doc": ["tuya"]},
    )

    logger.info("Created test project: %s", TEST_PROJECT_TAG)
    return project


@pytest.mark.asyncio
async def test_e2e_code_doc_linkage(setup_test_project):
    """
    THE ULTIMATE TEST: Prove AI can link Code and Documentation.
    
    Scenario:
    1. Mock-ingest a CODE chunk about Tuya device connection
    2. Real-ingest a DOC chunk (Excel) about Tuya authentication
    3. Search for "How to connect tuya device?"
    4. Verify: Results contain BOTH code and doc chunks
    
    This proves the Project Context creates semantic linkage.
    """
    project = setup_test_project

    # ===== STEP 1: Mock Ingest CODE Chunk =====
    logger.info("Step 1: Ingesting mock code chunk")

    code_content = """
def connect_tuya_device(device_id: str, token: str):
    \"\"\"
    Connect to Tuya IoT device using authentication token.
    
    Args:
        device_id: Unique device identifier
        token: Authentication token obtained via UDP discovery
    \"\"\"
    client = TuyaClient(device_id)
    client.authenticate(token)
    return client.connect()
"""

    code_metadata = RichChunkMetadata(
        file_path="lib/services/tuya_device.py",
        repo_name="smarthome-app",
        commit_hash="abc123def",
        project_tag=TEST_PROJECT_TAG,  # CRITICAL: Project linkage
        repo_category="main",
        ticket_ids=["SH-101"],
        commit_messages=["Implement Tuya device connection"],
        intent_summary="Context: [SH-101] Implement Tuya device connection",
    )

    # Generate embeddings for code
    embedding_service = await get_embedding_service()
    vector_service = await get_vector_service()

    code_embeddings = await embedding_service.embed_texts([code_content])
    code_dense = code_embeddings["dense"]
    code_sparse = code_embeddings["sparse"]

    # Store code chunk
    await vector_service.add_documents(
        documents=[
            {
                "content": code_content,
                **code_metadata.model_dump(),
            }
        ],
        dense_vectors=code_dense,
        sparse_vectors=code_sparse,
    )

    logger.info("✅ Code chunk stored in Qdrant")

    # ===== STEP 2: Real Ingest DOC Chunk (Excel) =====
    logger.info("Step 2: Ingesting real documentation (Excel)")

    # Create temp Excel file with Tuya documentation
    import tempfile

    import pandas as pd

    doc_data = {
        "Topic": ["Authentication", "Connection", "Error Handling"],
        "Description": [
            "Tuya devices require authentication token obtained via UDP discovery protocol on port 6666",
            "After authentication, establish persistent connection using device_id and token",
            "Handle connection timeout and retry with exponential backoff",
        ],
        "Reference": ["Tuya Cloud API Docs", "IoT Best Practices", "Error Codes"],
    }

    df = pd.DataFrame(doc_data)

    with tempfile.NamedTemporaryFile(
        suffix=".xlsx", delete=False
    ) as temp_excel:
        df.to_excel(temp_excel.name, index=False)
        excel_path = temp_excel.name

    # Ingest Excel using DocIngestor (skip AI extraction for speed)
    ingestor = DocIngestor()
    result = await ingestor.ingest_file(
        file_path=excel_path, 
        project_tag=TEST_PROJECT_TAG,
        skip_ai_extraction=True,  # Skip AI for faster testing
    )

    logger.info("✅ Documentation ingested: %s", result)

    # Cleanup
    Path(excel_path).unlink()

    # ===== STEP 3: The Search - Find Both Code and Doc =====
    logger.info("Step 3: Searching for semantic linkage")

    query = "How to connect tuya device and get authentication token?"

    # Generate query embeddings
    query_embeddings = await embedding_service.embed_texts([query])
    query_dense = query_embeddings["dense"][0]  # List of vectors -> take first
    query_sparse_list = query_embeddings["sparse"]  # List of sparse dicts
    query_sparse = query_sparse_list[0] if query_sparse_list else {"indices": [], "values": []}

    # Hybrid search with project filter
    results = await vector_service.hybrid_search(
        query=query,
        dense_vector=query_dense[0],
        sparse_vector=query_sparse[0],  # Already a dict with indices/values
        limit=10,
        filter_conditions={"project_tag": TEST_PROJECT_TAG},
    )

    logger.info("Search returned %d results", len(results))

    # ===== STEP 4: VERIFY - Both Code and Doc Found =====
    logger.info("Step 4: Verifying semantic linkage")

    # Extract source file paths
    result_files = [r.payload.get("file_path", "") for r in results]

    # Check for code chunk
    has_code = any("tuya_device.py" in f for f in result_files)

    # Check for doc chunk (marked as "documentation" in repo_name)
    has_doc = any(
        r.payload.get("repo_name") == "documentation" for r in results
    )

    # Log results
    for i, result in enumerate(results[:5]):
        logger.info(
            "Result %d: score=%.3f, file=%s, repo=%s",
            i + 1,
            result.score,
            result.payload.get("file_path", "N/A"),
            result.payload.get("repo_name", "N/A"),
        )

    # CRITICAL ASSERTIONS
    assert has_code, (
        "❌ FAILED: Code chunk not found in search results! "
        "AI cannot link code to query."
    )

    assert has_doc, (
        "❌ FAILED: Documentation chunk not found in search results! "
        "AI cannot link documentation to query."
    )

    # SUCCESS!
    logger.info("=" * 60)
    logger.info("✅ E2E LINKAGE TEST PASSED!")
    logger.info("AI successfully linked:")
    logger.info("  - Code: tuya_device.py (direct implementation)")
    logger.info("  - Doc: Excel documentation (authentication guide)")
    logger.info("Both found via Project Context: %s", TEST_PROJECT_TAG)
    logger.info("=" * 60)

    # Verify project_tag filtering works
    assert all(
        r.payload.get("project_tag") == TEST_PROJECT_TAG for r in results
    ), "Some results do not have correct project_tag filter"

    logger.info("✅ Project filtering verified")


@pytest.mark.asyncio
async def test_doc_ingestor_pdf():
    """Test PDF ingestion (unit test)."""
    # This is a simpler test for PDF functionality
    # Create a minimal PDF for testing if needed
    pytest.skip("PDF test requires sample PDF file - skipping for now")


@pytest.mark.asyncio
async def test_project_tag_validation():
    """Test that DocIngestor rejects invalid project tags."""
    ingestor = DocIngestor()

    # Create temp Excel
    import tempfile

    import pandas as pd

    df = pd.DataFrame({"test": ["data"]})
    with tempfile.NamedTemporaryFile(
        suffix=".xlsx", delete=False
    ) as temp_file:
        df.to_excel(temp_file.name, index=False)
        temp_path = temp_file.name

    # Try to ingest with invalid project tag
    with pytest.raises(ValueError, match="not found in registry"):
        await ingestor.ingest_file(
            file_path=temp_path, project_tag="nonexistent_project_12345"
        )

    # Cleanup
    Path(temp_path).unlink()

    logger.info("✅ Project tag validation works")
