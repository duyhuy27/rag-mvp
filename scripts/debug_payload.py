#!/usr/bin/env python3
"""Debug script to test ingestion payload."""

import asyncio
import os

import httpx
import json

async def test_payload():
    """Test ingestion with various payloads."""
    token = os.getenv("GITLAB_TOKEN", "")
    base_url = os.getenv("GITLAB_URL", "https://gitlab.com")

    # Payload from CLI - use GITLAB_TOKEN from env for clone_url
    payload1 = {
        "repo_url": f"{base_url}/your-group/your-repo.git",
        "branch": "develop",
        "clone_url": f"https://oauth2:{token}@{base_url.replace('https://', '').replace('http://', '')}/your-group/your-repo.git" if token else None,
        "context_description": "Example Flutter/cross-platform module"
    }
    
    # Simplified payload
    payload2 = {
        "repo_url": "https://github.com/test/repo.git",
        "branch": "main",
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        print("Testing Payload 1 (GitLab with all fields):")
        print(json.dumps(payload1, indent=2))
        
        try:
            resp = await client.post("http://localhost:8000/api/v1/ingest/git", json=payload1)
            print(f"\nStatus: {resp.status_code}")
            print(f"Response: {resp.text[:500]}\n")
        except Exception as e:
            print(f"Error: {e}\n")
        
        print("\n" + "="*50 + "\n")
        print("Testing Payload 2 (GitHub simple):")
        print(json.dumps(payload2, indent=2))
        
        try:
            resp = await client.post("http://localhost:8000/api/v1/ingest/git", json=payload2)
            print(f"\nStatus: {resp.status_code}")
            print(f"Response: {resp.text[:500]}\n")
        except Exception as e:
            print(f"Error: {e}\n")

if __name__ == "__main__":
    asyncio.run(test_payload())
