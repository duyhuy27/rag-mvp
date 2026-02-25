#!/usr/bin/env python3
"""Quick script to list accessible GitLab groups."""

import asyncio
import os

import httpx

GITLAB_URL = os.getenv("GITLAB_URL", "https://gitlab.com")
GITLAB_TOKEN = os.getenv("GITLAB_TOKEN", "")


async def list_groups():
    """List all accessible groups."""
    async with httpx.AsyncClient(verify=False, timeout=30.0) as client:
        try:
            headers = {"PRIVATE-TOKEN": GITLAB_TOKEN}
            response = await client.get(
                f"{GITLAB_URL}/api/v4/groups",
                headers=headers,
                params={"per_page": 20, "order_by": "name"}
            )
            
            print(f"Status: {response.status_code}\n")
            
            if response.status_code == 200:
                groups = response.json()
                print(f"Found {len(groups)} accessible groups:\n")
                print(f"{'ID':<10} {'Name':<40} {'Path'}")
                print("-" * 80)
                
                for group in groups:
                    print(f"{group['id']:<10} {group['name']:<40} {group['path']}")
                
                if groups:
                    print(f"\n💡 Use any of these Group IDs in the CLI tool")
                    return groups[0]['id']  # Return first group ID
            else:
                print(f"Error: {response.status_code}")
                print(response.text)
                
        except Exception as e:
            print(f"Error: {e}")
            return None


if __name__ == "__main__":
    if not GITLAB_TOKEN:
        print("❌ GITLAB_TOKEN not set. Set it in .env or: export GITLAB_TOKEN=glpat-xxx")
        exit(1)
    asyncio.run(list_groups())
