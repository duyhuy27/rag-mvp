#!/usr/bin/env python3
"""Debug script to test ingestion payload."""

import asyncio
import httpx
import json

async def test_payload():
    """Test ingestion with various payloads."""
    
    # Payload from CLI
    payload1 = {
        "repo_url": "https://gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter.git",
        "branch": "develop",
        "clone_url": "https://oauth2:glpat-GZTu5NfeKg9QJjNF-ejd@gitlab.vnpt-technology.vn/enterprise/stc-mobile/flutter/camera-module-flutter.git",
        "context_description": "Flutter module to change from native to cross platform"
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
