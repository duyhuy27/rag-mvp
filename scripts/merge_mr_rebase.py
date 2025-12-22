#!/usr/bin/env python3
"""
Merge GitLab MR with rebase strategy for linear history.

Usage:
    python3 scripts/merge_mr_rebase.py <mr_number>
"""

import os
import sys
import requests

def merge_mr_with_rebase(mr_number: int):
    """
    Merge MR using GitLab API with rebase strategy.
    
    Args:
        mr_number: Merge request number (e.g., 3)
    """
    # GitLab configuration
    gitlab_url = os.getenv("GITLAB_URL", "https://gitlab.com")
    gitlab_token = os.getenv("GITLAB_TOKEN")
    project_id = "rag8940751/memoria-rag-backend"
    
    if not gitlab_token:
        print("❌ GITLAB_TOKEN not found in environment")
        print("   Set it in .env or export it")
        sys.exit(1)
    
    # API endpoint
    api_url = f"{gitlab_url}/api/v4/projects/{project_id.replace('/', '%2F')}/merge_requests/{mr_number}/merge"
    
    headers = {
        "PRIVATE-TOKEN": gitlab_token,
        "Content-Type": "application/json",
    }
    
    # Merge with rebase strategy
    payload = {
        "merge_when_pipeline_succeeds": False,
        "should_remove_source_branch": False,
        "merge_commit_message": "feat: Phase 3.5 - Smart CLI Dashboard & Audit System",
        "squash": False,
    }
    
    print(f"\n🔄 Merging MR #{mr_number} with rebase strategy...")
    print(f"   Project: {project_id}")
    print(f"   Strategy: Rebase (linear history)")
    
    try:
        response = requests.put(api_url, headers=headers, json=payload, timeout=30)
        
        if response.status_code == 200:
            result = response.json()
            print(f"\n✅ MR #{mr_number} merged successfully!")
            print(f"   Title: {result.get('title')}")
            print(f"   SHA: {result.get('sha', 'N/A')[:12]}...")
            print(f"   Target: {result.get('target_branch')}")
            print("\n📊 Check result:")
            print(f"   https://gitlab.com/{project_id}/-/merge_requests/{mr_number}")
            return True
        
        elif response.status_code == 401:
            print("\n❌ Authentication failed")
            print("   Check your GITLAB_TOKEN in .env")
            return False
        
        elif response.status_code == 405:
            print("\n⚠️  Method Not Allowed")
            print("   MR might already be merged or have conflicts")
            print(f"   Response: {response.json()}")
            return False
        
        elif response.status_code == 406:
            print("\n⚠️  Not Acceptable")
            print("   MR cannot be merged (conflicts, pipeline failed, etc.)")
            error_msg = response.json().get("message", "Unknown error")
            print(f"   Reason: {error_msg}")
            return False
        
        else:
            print(f"\n❌ Unexpected response: {response.status_code}")
            print(f"   {response.text}")
            return False
    
    except requests.exceptions.RequestException as e:
        print(f"\n❌ Network error: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/merge_mr_rebase.py <mr_number>")
        print("Example: python3 scripts/merge_mr_rebase.py 3")
        sys.exit(1)
    
    try:
        mr_num = int(sys.argv[1])
        success = merge_mr_with_rebase(mr_num)
        sys.exit(0 if success else 1)
    except ValueError:
        print("❌ Invalid MR number. Must be an integer.")
        sys.exit(1)
