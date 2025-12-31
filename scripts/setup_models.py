#!/usr/bin/env python3
"""
Automated Ollama Model Provisioning Script
Phase 3.7.1: AI Infrastructure

Auto-downloads required LLM models for Document Intelligence.
Run inside Docker container or manually after starting Ollama service.

Usage:
    docker compose exec api python scripts/setup_models.py
"""

import logging
import os
import sys
import time
from typing import Optional

try:
    import ollama
except ImportError:
    print("ERROR: ollama package not installed. Run: pip install ollama")
    sys.exit(1)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Configuration
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")
REQUIRED_MODELS = [
    "llama3.2:3b",  # Primary model (3B params, CPU-optimized)
]
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds
CONNECTION_TIMEOUT = 60  # seconds


def wait_for_ollama(base_url: str, timeout: int = CONNECTION_TIMEOUT) -> bool:
    """
    Wait for Ollama service to be ready.

    Args:
        base_url: Ollama API URL
        timeout: Max wait time in seconds

    Returns:
        True if service is ready, False otherwise
    """
    logger.info(f"Waiting for Ollama service at {base_url}...")

    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            client = ollama.Client(host=base_url)
            client.list()  # Test connection
            logger.info("✓ Ollama service is ready")
            return True
        except ConnectionError as e:
            logger.debug(f"Connection failed (expected if container starting): {e}")
            time.sleep(2)
        except Exception as e:
            # Robust error handling per Tech Lead requirement
            logger.debug(f"Unexpected error during connection: {e}")
            time.sleep(2)

    logger.error(f"✗ Ollama service not available after {timeout}s")
    return False


def check_model_exists(client: ollama.Client, model_name: str) -> bool:
    """
    Check if model already exists in Ollama.

    Args:
        client: Ollama client instance
        model_name: Model name to check (e.g., 'llama3.2:3b')

    Returns:
        True if model exists, False otherwise
    """
    try:
        response = client.list()
        models = response.get("models", [])
        existing_models = [m["name"] for m in models]

        return model_name in existing_models
    except Exception as e:
        logger.error(f"Failed to list models: {e}")
        return False


def pull_model(client: ollama.Client, model_name: str) -> bool:
    """
    Pull (download) a model from Ollama registry.

    Args:
        client: Ollama client instance
        model_name: Model name to pull

    Returns:
        True if successful, False otherwise
    """
    logger.info(f"Pulling model: {model_name} (this may take several minutes)...")

    try:
        # Stream progress
        last_status = None
        for progress in client.pull(model_name, stream=True):
            status = progress.get("status", "")

            # Log only when status changes (reduce noise)
            if status != last_status and status:
                logger.info(f"  {status}")
                last_status = status

        logger.info(f"✓ Successfully pulled {model_name}")
        return True
    except Exception as e:
        logger.error(f"✗ Failed to pull {model_name}: {e}")
        return False


def main():
    """Main provisioning logic."""
    logger.info("=== Ollama Model Provisioning ===")

    # Wait for service with robust error handling
    if not wait_for_ollama(OLLAMA_BASE_URL):
        logger.error("Cannot proceed without Ollama service")
        sys.exit(1)

    # Initialize client
    try:
        client = ollama.Client(host=OLLAMA_BASE_URL)
    except Exception as e:
        logger.error(f"Failed to initialize Ollama client: {e}")
        sys.exit(1)

    # Process each model
    success_count = 0
    for model_name in REQUIRED_MODELS:
        logger.info(f"\n--- Processing: {model_name} ---")

        # Check if already exists
        if check_model_exists(client, model_name):
            logger.info(f"✓ Model {model_name} already exists (skipping)")
            success_count += 1
            continue

        # Pull with retries
        for attempt in range(1, MAX_RETRIES + 1):
            logger.info(f"Pull attempt {attempt}/{MAX_RETRIES}")
            if pull_model(client, model_name):
                success_count += 1
                break

            if attempt < MAX_RETRIES:
                logger.warning(f"Retrying in {RETRY_DELAY}s...")
                time.sleep(RETRY_DELAY)
        else:
            logger.error(
                f"✗ Failed to pull {model_name} after {MAX_RETRIES} attempts"
            )

    # Summary
    logger.info(f"\n=== Provisioning Complete ===")
    logger.info(f"Success: {success_count}/{len(REQUIRED_MODELS)} models")

    if success_count < len(REQUIRED_MODELS):
        logger.warning(
            "Some models failed to provision. Document Intelligence may be limited."
        )
        sys.exit(1)

    logger.info("✓ All required models ready")


if __name__ == "__main__":
    main()
