#!/usr/bin/env python3
"""
Quick script to trigger ingestion for develop branch.
Tests Phase 3.5 sensor detection.
"""

import asyncio
import os
import httpx

async def trigger_develop_ingest():
    """Trigger ingestion for develop branch."""
    
    # Configuration
    api_url = "http://localhost:8000"
    repo_url = "https://gitlab.com/rag8940751/memoria-rag-backend.git"
    branch = "develop"
    token = os.getenv("GITLAB_TOKEN", "")
    
    # Build authenticated clone URL
    from urllib.parse import urlparse, urlunparse
    parsed = urlparse(repo_url)
    clone_netloc = f"oauth2:{token}@{parsed.hostname}"
    clone_url = urlunparse((
        parsed.scheme,
        clone_netloc,
        parsed.path,
        parsed.params,
        parsed.query,
        parsed.fragment,
    ))
    
    payload = {
        "repo_url": repo_url,
        "branch": branch,
        "clone_url": clone_url,
        "context_description": "Phase 3.5 test ingestion - develop branch with new CLI dashboard code",
    }
    
    print(f"\n🚀 Triggering ingestion for {branch} branch...")
    print(f"   Repo: memoria-rag-backend")
    print(f"   Context: Phase 3.5 test\n")
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.post(
                f"{api_url}/api/v1/ingest/git",
                json=payload
            )
            response.raise_for_status()
            result = response.json()
            
            print(f"✅ Ingestion triggered successfully!")
            print(f"   Task ID: {result.get('task_id')}")
            print(f"   Status: {result.get('status')}\n")
            
            print("📊 Monitor progress:")
            print("   docker logs -f team-brain-api\n")
            
            return result
            
        except Exception as e:
            print(f"❌ Failed to trigger ingestion: {e}")
            return None

if __name__ == "__main__":
    asyncio.run(trigger_develop_ingest())
