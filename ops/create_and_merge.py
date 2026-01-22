#!/usr/bin/env python3
"""Create and merge MR via GitLab API."""
import os
import sys
import time
import requests
from dotenv import load_dotenv

load_dotenv()

token = os.getenv('GITLAB_TOKEN')
project_id = 'rag8940751%2Fmemoria-rag-backend'
base_url = f'https://gitlab.com/api/v4/projects/{project_id}'
headers = {'PRIVATE-TOKEN': token}

source_branch = sys.argv[1] if len(sys.argv) > 1 else 'feat/phase-3.7.3-git-auto-link'
target_branch = sys.argv[2] if len(sys.argv) > 2 else 'develop'
title = sys.argv[3] if len(sys.argv) > 3 else 'feat: Phase 3.7.3 - Git Ingestor Multi-Pattern Support'

# Step 1: Create MR
print(f"Creating MR: {source_branch} -> {target_branch}")
response = requests.post(
    f'{base_url}/merge_requests',
    headers=headers,
    json={
        'source_branch': source_branch,
        'target_branch': target_branch,
        'title': title,
        'remove_source_branch': True
    }
)

if not response.ok:
    print(f"Error creating MR: {response.status_code}")
    print(response.text)
    sys.exit(1)

mr = response.json()
mr_iid = mr['iid']
print(f"✅ MR Created: !{mr_iid}")
print(f"   URL: {mr['web_url']}")

# Step 2: Check if rebase needed and do merge
print(f"\nMerging MR !{mr_iid}...")

# First, try to merge with rebase
merge_response = requests.put(
    f'{base_url}/merge_requests/{mr_iid}/merge',
    headers=headers,
    json={
        'merge_when_pipeline_succeeds': False,
        'should_remove_source_branch': True,
        'squash': False
    }
)

if merge_response.ok:
    print(f"✅ MR !{mr_iid} merged successfully!")
    print(f"   Merged into: {target_branch}")
else:
    # Try rebase first
    print("Attempting rebase...")
    rebase_response = requests.put(
        f'{base_url}/merge_requests/{mr_iid}/rebase',
        headers=headers
    )
    
    if rebase_response.ok:
        print("Rebase started, waiting...")
        time.sleep(5)
        
        # Retry merge
        merge_response = requests.put(
            f'{base_url}/merge_requests/{mr_iid}/merge',
            headers=headers,
            json={
                'merge_when_pipeline_succeeds': False,
                'should_remove_source_branch': True,
                'squash': False
            }
        )
        
        if merge_response.ok:
            print(f"✅ MR !{mr_iid} merged successfully after rebase!")
        else:
            print(f"Error merging: {merge_response.status_code}")
            print(merge_response.text)
    else:
        print(f"Error rebasing: {rebase_response.status_code}")
        print(rebase_response.text)
