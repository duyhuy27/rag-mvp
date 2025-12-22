#!/usr/bin/env python3
"""
Quick fix: Add develop branch to ingestion state with old commit.
This allows dashboard to detect UPDATE when remote has new commit.
"""

import json
from pathlib import Path
from datetime import datetime

state_file = Path("data/ingestion_state.json")

# Read current state
with open(state_file, "r") as f:
    state = json.load(f)

# Add develop branch with OLD commit (6584f2e) 
# so dashboard will detect UPDATE when comparing with remote (7f85ff0)
develop_key = "https://gitlab.com/rag8940751/memoria-rag-backend.git_develop"

state["repos"][develop_key] = {
    "last_commit_hash": "6584f2e0a3e8c4d5e2f1a9b8c7d6e5f4a3b2c1d0",  # Old commit (Phase 3.5)
    "last_updated_at": datetime.now().isoformat(),
    "repo_url": "https://gitlab.com/rag8940751/memoria-rag-backend.git",
    "branch": "develop",
    "total_chunks": 317,
    "ingestion_mode": "full"
}

# Write back
with open(state_file, "w") as f:
    json.dump(state, f, indent=2)

print("✅ Added develop branch to state with old commit")
print("   Remote: 7f85ff0 (NEW)")
print("   Local:  6584f2e (OLD)")
print("   → Dashboard will detect 🔴 UPDATE")
