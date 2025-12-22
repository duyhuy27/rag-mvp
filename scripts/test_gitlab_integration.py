#!/usr/bin/env python3
"""Quick test GitLab API integration."""

import asyncio
import os
import sys
sys.path.insert(0, '/app')

from scripts.lib.gitlab_client import GitLabClient


async def test_gitlab_api():
    """Test fetching update details."""
    
    client = GitLabClient()
    
    print(f"Token present: {bool(client.token)}")
    print(f"Token prefix: {client.token[:10] if client.token else 'N/A'}...")
    print()
    
    # Test compare commits
    repo_url = "https://gitlab.com/rag8940751/memoria-rag-backend.git"
    from_sha = "7f85ff0fd2d42d0a9017414d7800e41e4b73ce1f"  # Old
    to_sha = "3a74e2bfc4c63e3ce2b55f57777814d3c90169f8"  # New (MR #4)
    
    print(f"Comparing commits:")
    print(f"  From: {from_sha[:12]}")
    print(f"  To:   {to_sha[:12]}\n")
    
    details = await client.get_update_details(repo_url, from_sha, to_sha)
    
    print("Result:")
    print(f"  Commits: {len(details.get('commits', []))}")
    print(f"  Files: {len(details.get('files', []))}")
    print(f"  MR Info: {details.get('mr_info') is not None}")
    print(f"  Stats: {details.get('stats')}")
    
    if details.get('commits'):
        print(f"\nFirst commit:")
        print(f"  {details['commits'][0]}")
    
    if details.get('mr_info'):
        print(f"\nMR Info:")
        mr = details['mr_info']
        print(f"  !{mr.get('iid')} - {mr.get('title')}")
        print(f"  Author: {mr.get('author')}")


if __name__ == "__main__":
    asyncio.run(test_gitlab_api())
