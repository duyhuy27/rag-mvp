"""
Infrastructure Tests for Phase 3.7.1
Verify system dependencies and service connectivity.

Run:
    pytest tests/phase3_7/test_infra.py -v
"""

import logging

import pytest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TestSystemDependencies:
    """Test OS-level libraries required by Docling."""

    def test_docling_import(self):
        """
        Test 1: Verify Docling can import (system libs present).

        CRITICAL: If this fails, Dockerfile is missing required system packages.
        Required: libgl1-mesa-glx, libglib2.0-0

        Expected: No ImportError
        """
        try:
            from docling.document_converter import DocumentConverter

            logger.info("✓ Docling imports successfully")
            assert DocumentConverter is not None
        except ImportError as e:
            pytest.fail(
                f"Docling import failed. Missing system library?\n"
                f"Error: {e}\n"
                f"Required packages: libgl1-mesa-glx, libglib2.0-0, poppler-utils"
            )

    def test_instructor_installation(self):
        """Verify instructor is installed for structured extraction (Phase 3.7)."""
        try:
            import instructor
            
            # Verify it's a valid module
            assert hasattr(instructor, "patch") or hasattr(instructor, "__version__")
            
        except ImportError as e:
            pytest.fail(
                f"instructor not installed. Check: pip list | grep instructor\n"
                f"Error: {e}"
            )

    def test_ollama_client_import(self):
        """
        Test 3: Verify Ollama Python SDK is installed.

        Expected: ollama.Client class available
        """
        try:
            import ollama

            logger.info("✓ Ollama SDK installed")
            assert ollama.Client is not None
        except ImportError as e:
            pytest.fail(f"Ollama SDK not installed. Error: {e}")


class TestOllamaConnectivity:
    """Test connectivity to Ollama service."""

    def test_ollama_service_reachable(self):
        """
        Test 4: Ping Ollama service from API container.

        CRITICAL: If this fails, docker-compose networking is broken.
        Expected URL: http://ollama:11434

        Expected: HTTP 200, JSON response with models list
        """
        import httpx

        ollama_url = "http://ollama:11434/api/tags"

        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(ollama_url)
                response.raise_for_status()

                data = response.json()
                logger.info("✓ Ollama service reachable")
                logger.info(f"  Models available: {len(data.get('models', []))}")

                assert response.status_code == 200
        except httpx.ConnectError as e:
            pytest.fail(
                f"Cannot reach Ollama service.\n"
                f"URL: {ollama_url}\n"
                f"Error: {e}\n"
                f"Check: docker compose logs ollama"
            )
        except httpx.HTTPStatusError as e:
            pytest.fail(f"Ollama service returned error: {e}")
        except Exception as e:
            pytest.fail(f"Unexpected error: {e}")

    def test_model_availability(self):
        """
        Test 5: Verify required model is available.

        Expected: llama3.2:3b present (or skip if not yet provisioned).
        """
        import httpx

        ollama_url = "http://ollama:11434/api/tags"
        required_model = "llama3.2:3b"

        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(ollama_url)
                data = response.json()

                available_models = [m["name"] for m in data.get("models", [])]
                logger.info(f"Available models: {available_models}")

                if required_model not in available_models:
                    pytest.skip(
                        f"Required model not found. Run: python scripts/setup_models.py\n"
                        f"Expected: {required_model}\n"
                        f"Available: {available_models}"
                    )

                logger.info(f"✓ Required model '{required_model}' is available")
        except Exception as e:
            pytest.skip(f"Cannot verify models (service may be starting): {e}")


class TestPydanticCompatibility:
    """Test Pydantic version compatibility (Tech Lead requirement)."""

    def test_pydantic_v2_present(self):
        """
        Test 6: Verify Pydantic v2 is installed (FastAPI requirement).

        CRITICAL: Ensure langextract did not downgrade Pydantic to v1.

        Expected: Pydantic version starts with '2.'
        """
        try:
            import pydantic

            version = pydantic.__version__
            logger.info(f"✓ Pydantic version: {version}")

            assert version.startswith("2."), (
                f"Pydantic v2 required for FastAPI, found: {version}\n"
                f"langextract may have downgraded it. Check: pip list | grep pydantic"
            )
        except AssertionError:
            raise
        except Exception as e:
            pytest.fail(f"Cannot verify Pydantic version: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
