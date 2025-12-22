#!/usr/bin/env python3
"""
Test Phase 3 INCREMENTAL Ingestion.
This should detect changes between dev_phase_2.5 and develop.
"""

import asyncio
import httpx

API_BASE = "http://localhost:8000"

async def test_incremental_ingest():
    """Test incremental ingest after develop branch update."""
    
    payload = {
        "repo_url": "https://gitlab.com/rag8940751/memoria-rag-backend.git",
        "branch": "develop",  # Changed to develop (has new commits vs dev_phase_2.5)
    }
    
    print("\n=== Testing INCREMENTAL INGEST (After Updates) ===")
    print(f"Repo: {payload['repo_url']}")
    print(f"Branch: {payload['branch']}")
    print(f"Previous state: dev_phase_2.5 @ 31899b61 (275 chunks)")
    print(f"Expected: Incremental mode with git diff\n")
    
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
            print(f"✓ Ingestion triggered: Task ID = {task_id}")
            print("Check logs: docker-compose logs -f api | grep -E 'mode|incremental|diff'")
            return task_id
        else:
            print(f"✗ Failed: {result}")
            return None

if __name__ == "__main__":
    asyncio.run(test_incremental_ingest())
