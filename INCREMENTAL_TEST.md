# Phase 3 Incremental Ingestion Test

This file is created to test incremental ingestion logic.

## Test Scenario
- Previous state: `605a3de6` (277 chunks)
- Current state: Will be new commit
- Expected mode: `incremental`
- Expected git diff: Added file (A status)

## Expected Behavior
1. StateManager finds previous state for develop branch
2. Git diff detects this new file
3. Only this file gets processed and indexed
4. State updated with new commit
5. Total chunks = 277 + ~1-2 (from this file)
