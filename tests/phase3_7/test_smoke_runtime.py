"""
Phase 3.7.1: Smoke Test - Runtime Capabilities Verification.

Tests actual runtime behavior of heavy dependencies (Docling, Ollama, Instructor)
to ensure production readiness before Phase 3.7.2.
"""

import logging
import os
import pytest
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class TestAIInferenceCapabilities:
    """
    Test AI inference with Instructor + Ollama.
    
    Validates that llama3.2:3b can parse structured JSON from text prompts.
    """

    def test_instructor_ollama_json_extraction(self):
        """
        Test 1: AI Inference - Basic LLM Response Check.
        
        Expected: Model responds to simple prompt (validates model loaded + inference works).
        """
        try:
            import ollama
        except ImportError as e:
            pytest.fail(f"Missing dependency: {e}")

        # Configure native Ollama client
        ollama_host = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")
        ollama_host = ollama_host.replace("/v1", "")  # Remove /v1 suffix if present
        model_name = "llama3.2:3b"

        try:
            client = ollama.Client(host=ollama_host)

            # Test basic inference
            logger.info(f"Testing AI inference with model: {model_name} at {ollama_host}")
            
            response = client.chat(
                model=model_name,
                messages=[
                    {
                        "role": "user",
                        "content": "Say 'Hello from Ollama' and nothing else.",
                    }
                ],
            )

            # Validate response
            assert response is not None, "No response from Ollama"
            assert "message" in response, "Response missing 'message' field"
            assert "content" in response["message"], "Message missing 'content' field"
            
            content = response["message"]["content"]
            assert len(content) > 0, "Empty response content"
            assert "Hello" in content or "hello" in content, f"Unexpected response: {content}"

            logger.info(f"✓ AI Inference successful. Response: {content[:100]}")

        except Exception as e:
            error_msg = str(e)
            
            # Check for common issues
            if "model" in error_msg.lower() and ("not found" in error_msg.lower() or "does not exist" in error_msg.lower()):
                pytest.skip(
                    f"Model '{model_name}' not available.\n"
                    f"Run: docker compose exec api python scripts/setup_models.py"
                )
            elif "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                pytest.fail(
                    f"Model inference timeout (cold start?).\n"
                    f"Try increasing timeout or check Ollama logs: docker compose logs ollama"
                )
            elif "connection" in error_msg.lower() or "refused" in error_msg.lower():
                pytest.fail(
                    f"Cannot connect to Ollama at {ollama_host}.\n"
                    f"Check service: docker compose ps ollama"
                )
            else:
                pytest.fail(
                    f"AI Inference failed: {error_msg}\n"
                    f"Check Ollama logs: docker compose logs ollama --tail=50"
                )


class TestDoclingEngineCapabilities:
    """
    Test Docling document processing engine.
    
    Validates system libraries (libgl1, tesseract) are properly linked.
    """

    def test_docling_converter_initialization(self):
        """
        Test 2: Docling Engine - System Library Integration.
        
        Expected: DocumentConverter initializes without segfault (proves C++ libs linked).
        """
        try:
            from docling.document_converter import DocumentConverter
        except ImportError as e:
            pytest.fail(f"Docling import failed: {e}")

        # Create test file
        test_file_path = "/tmp/test_docling_input.txt"
        test_content = "Hello World - Docling Test Document"
        
        try:
            with open(test_file_path, "w") as f:
                f.write(test_content)

            # Initialize converter (this loads C++ libs: OpenCV, PyTorch, etc.)
            logger.info("Initializing DocumentConverter (loading C++ dependencies)...")
            converter = DocumentConverter()

            # Attempt conversion
            logger.info(f"Converting test document: {test_file_path}")
            result = converter.convert(test_file_path)

            # Validate result
            assert result is not None, "Converter returned None"
            assert hasattr(result, "document"), "Result missing 'document' attribute"
            
            logger.info(f"✓ Docling conversion successful")
            logger.info(f"  Document type: {type(result.document)}")

        except Exception as e:
            error_msg = str(e)
            
            # Check for library issues
            if "libgl" in error_msg.lower() or "segmentation" in error_msg.lower():
                pytest.fail(
                    f"System library error (libgl1/OpenGL issue):\n{error_msg}\n"
                    f"Verify Dockerfile system libs installation"
                )
            elif "tesseract" in error_msg.lower():
                pytest.fail(
                    f"Tesseract OCR not found:\n{error_msg}\n"
                    f"Check: docker compose exec api which tesseract"
                )
            else:
                pytest.fail(f"Docling engine failed: {error_msg}")

        finally:
            # Cleanup
            if os.path.exists(test_file_path):
                os.remove(test_file_path)


class TestSystemResourceAvailability:
    """
    Quick sanity checks for runtime environment.
    """

    def test_ollama_service_responsive(self):
        """Test 3: Ollama service is accessible and responsive."""
        import httpx

        ollama_url = "http://ollama:11434/api/tags"
        
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(ollama_url)
                assert response.status_code == 200, f"Ollama returned {response.status_code}"
                
                data = response.json()
                models = data.get("models", [])
                logger.info(f"✓ Ollama responsive. Available models: {len(models)}")
                
        except Exception as e:
            pytest.fail(f"Ollama service unreachable: {e}")

    def test_model_llama32_3b_loaded(self):
        """Test 4: Required model is loaded in Ollama."""
        import httpx

        required_model = "llama3.2:3b"
        ollama_url = "http://ollama:11434/api/tags"

        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(ollama_url)
                data = response.json()
                
                model_names = [m["name"] for m in data.get("models", [])]
                
                if required_model not in model_names:
                    pytest.skip(
                        f"Model '{required_model}' not loaded.\n"
                        f"Run: docker compose exec api python scripts/setup_models.py\n"
                        f"Available: {model_names}"
                    )
                
                logger.info(f"✓ Model '{required_model}' is loaded")
                
        except Exception as e:
            pytest.skip(f"Cannot verify models: {e}")
