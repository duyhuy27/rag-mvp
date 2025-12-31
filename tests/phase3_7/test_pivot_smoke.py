"""
Phase 3.7.1: Pivot Smoke Test - Stable Stack Verification.

Tests production-ready alternatives after Docling issues:
- PyPDFLoader (LangChain) for PDF parsing
- Instructor OpenAI mode for structured extraction
"""

import logging
import os
import pytest
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class TestPDFParsingCapabilities:
    """
    Test PDF parsing with PyPDFLoader (LangChain).
    
    Validates stable alternative to Docling for PDF processing.
    """

    def test_pypdf_loader_import_and_basic_parsing(self):
        """
        Test 1: PyPDFLoader - Import Check & Basic Functionality.
        
        Expected: PyPDFLoader loads successfully and can process PDF content.
        """
        try:
            from langchain_community.document_loaders import PyPDFLoader
        except ImportError as e:
            pytest.fail(
                f"PyPDFLoader import failed.\n"
                f"Error: {e}\n"
                f"Ensure 'pypdf' is installed: pip install pypdf"
            )

        # Create a minimal valid PDF file
        test_pdf_path = "/tmp/test_pivot.pdf"
        
        try:
            # Create minimal PDF with valid structure
            pdf_content = b"""%PDF-1.4
1 0 obj
<<
/Type /Catalog
/Pages 2 0 R
>>
endobj
2 0 obj
<<
/Type /Pages
/Kids [3 0 R]
/Count 1
>>
endobj
3 0 obj
<<
/Type /Page
/Parent 2 0 R
/Resources <<
/Font <<
/F1 <<
/Type /Font
/Subtype /Type1
/BaseFont /Helvetica
>>
>>
>>
/MediaBox [0 0 612 792]
/Contents 4 0 R
>>
endobj
4 0 obj
<<
/Length 44
>>
stream
BT
/F1 12 Tf
100 700 Td
(Hello PDF Test) Tj
ET
endstream
endobj
xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000317 00000 n 
trailer
<<
/Size 5
/Root 1 0 R
>>
startxref
410
%%EOF"""

            with open(test_pdf_path, 'wb') as f:
                f.write(pdf_content)

            # Initialize PyPDFLoader
            logger.info(f"Initializing PyPDFLoader with: {test_pdf_path}")
            loader = PyPDFLoader(test_pdf_path)

            # Load and parse PDF
            logger.info("Loading PDF content...")
            docs = loader.load()

            # Validate results
            assert docs is not None, "PyPDFLoader returned None"
            assert len(docs) > 0, "No documents extracted from PDF"
            assert hasattr(docs[0], 'page_content'), "Document missing page_content attribute"
            
            content = docs[0].page_content
            assert len(content) > 0, "Empty page content"
            assert "Hello PDF Test" in content or "PDF" in content, f"Unexpected content: {content}"

            logger.info(f"✓ PyPDFLoader successful. Extracted {len(docs)} page(s)")
            logger.info(f"  Sample content: {content[:100]}")

        except Exception as e:
            error_msg = str(e)
            
            if "pypdf" in error_msg.lower() or "pdf" in error_msg.lower() and "not found" in error_msg.lower():
                pytest.fail(
                    f"pypdf library missing:\n{error_msg}\n"
                    f"Install: docker compose exec api pip install pypdf"
                )
            else:
                pytest.fail(f"PyPDFLoader failed: {error_msg}")

        finally:
            # Cleanup
            if os.path.exists(test_pdf_path):
                os.remove(test_pdf_path)


class TestStructuredExtractionCapabilities:
    """
    Test structured extraction with Instructor (OpenAI mode).
    
    Validates Instructor works with Ollama via OpenAI-compatible endpoint.
    """

    def test_instructor_openai_mode_extraction(self):
        """
        Test 2: Instructor OpenAI Mode - Structured JSON Extraction.
        
        Expected: Instructor extracts structured data via Ollama OpenAI endpoint.
        """
        try:
            import instructor
            from openai import OpenAI
        except ImportError as e:
            pytest.fail(f"Missing dependency: {e}")

        # Define extraction schema
        class ProjectInfo(BaseModel):
            name: str
            status: str

        # Configure Instructor with Ollama OpenAI-compatible endpoint
        ollama_base_url = "http://ollama:11434/v1"
        model_name = "llama3.2:3b"

        try:
            # Patch OpenAI client with Instructor
            logger.info("Initializing Instructor with OpenAI mode...")
            client = instructor.from_openai(
                OpenAI(
                    base_url=ollama_base_url,
                    api_key="ollama",  # Ollama doesn't validate key
                ),
                mode=instructor.Mode.JSON,
            )

            # Test structured extraction
            logger.info(f"Testing structured extraction with model: {model_name}")
            
            result = client.chat.completions.create(
                model=model_name,
                messages=[
                    {
                        "role": "user",
                        "content": "Extract project information: Project Apollo is currently Active.",
                    }
                ],
                response_model=ProjectInfo,
                max_retries=2,
            )

            # Validate structured output
            assert isinstance(result, ProjectInfo), f"Expected ProjectInfo, got {type(result)}"
            assert hasattr(result, 'name'), "Missing 'name' attribute"
            assert hasattr(result, 'status'), "Missing 'status' attribute"
            
            # Relaxed validation (LLM may vary exact output)
            assert len(result.name) > 0, "Empty project name"
            assert len(result.status) > 0, "Empty project status"
            
            # Log successful extraction
            logger.info(f"✓ Instructor extraction successful:")
            logger.info(f"  Project Name: {result.name}")
            logger.info(f"  Project Status: {result.status}")

        except Exception as e:
            error_msg = str(e)
            
            # Check for common issues
            if "model" in error_msg.lower() and ("not found" in error_msg.lower() or "does not exist" in error_msg.lower()):
                pytest.skip(
                    f"Model '{model_name}' not available.\n"
                    f"Run: docker compose exec api python scripts/setup_models.py"
                )
            elif "404" in error_msg or "not found" in error_msg.lower() and "/v1" in error_msg:
                pytest.fail(
                    f"OpenAI-compatible endpoint not working.\n"
                    f"Error: {error_msg}\n"
                    f"Check Ollama supports /v1 endpoint: docker compose logs ollama --tail=20"
                )
            elif "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                pytest.fail(
                    f"Extraction timeout (cold start or CPU overload).\n"
                    f"Increase timeout or check resources: docker stats"
                )
            else:
                pytest.fail(
                    f"Instructor extraction failed: {error_msg}\n"
                    f"Check Ollama logs: docker compose logs ollama --tail=30"
                )


class TestStackIntegration:
    """
    Integration sanity checks for the pivot stack.
    """

    def test_langchain_imports_available(self):
        """Test 3: LangChain components are accessible."""
        try:
            from langchain.text_splitter import RecursiveCharacterTextSplitter
            from langchain_community.document_loaders import PyPDFLoader
            from langchain.schema import Document
            
            logger.info("✓ LangChain PDF stack imports successful")
            
        except ImportError as e:
            pytest.fail(f"LangChain import failed: {e}")
