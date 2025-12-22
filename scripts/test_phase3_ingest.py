#!/usr/bin/env python3
"""
Test Phase 3 Incremental Ingestion with actual repo.
"""

import asyncio
import httpx

API_BASE = "http://localhost:8000"

async def test_full_ingest():
    """Test full ingest of memoria-rag-backend repo."""
    
    payload = {
        "repo_url": "https://gitlab.com/rag8940751/memoria-rag-backend.git",
        "branch": "dev_phase_2.5",
    }
    
    print("\n=== Testing FULL INGEST (First Time) ===")
    print(f"Repo: {payload['repo_url']}")
    print(f"Branch: {payload['branch']}\n")
    
    async with httpx.AsyncClient(timeout=300.0) as client:
        response = await client.post(
            f"{API_BASE}/api/v1/ingest/git",
            json=payload
        )
        
        result = response.json()
        print(f"Status Code: {response.status_code}")
        print(f"Response: {result}\n")
        
        if response.status_code == 202:
            task_id = result.get("task_id")
            print(f"✓ Full ingest triggered: Task ID = {task_id}")
            print("Check logs: docker-compose logs -f api")
            return task_id
        else:
            print(f"✗ Failed: {result}")
            return None

if __name__ == "__main__":
    asyncio.run(test_full_ingest())
