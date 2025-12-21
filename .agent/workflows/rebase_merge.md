---
description: Rebase and merge GitLab Merge Request with clean history
---

# Git Rebase Merge Workflow

## Purpose
Automatically rebase a feature branch onto target branch (develop/main) before merging, ensuring linear git history without merge commits.

## When to Use
- When you have a Merge Request URL like: `https://gitlab.com/rag8940751/memoria-rag-backend/-/merge_requests/1`
- You want clean, professional git history (no "Merge branch..." commits)
- You want to maintain chronological order of commits

## Prerequisites
1. GitLab Merge Request created
2. All CI/CD checks passed (optional but recommended)
3. No merge conflicts with target branch

---

## Workflow Steps

### Step 1: Fetch Latest Changes
```bash
# Update all remote branches
git fetch origin

# Check current branch
git branch --show-current
```

### Step 2: Rebase onto Target Branch
```bash
# Switch to your feature branch (if not already)
git checkout dev_phase_2.5

# Rebase onto develop (or main)
git rebase origin/develop

# If conflicts occur, resolve them:
# 1. Fix conflicts in files
# 2. git add <resolved-files>
# 3. git rebase --continue
```

### Step 3: Force Push (Rewrite History)
```bash
# Force push rebased branch
// turbo
git push origin dev_phase_2.5 --force-with-lease
```

**Note:** `--force-with-lease` is safer than `--force` (prevents overwriting others' work)

### Step 4: Merge via GitLab UI
1. Go to MR: https://gitlab.com/rag8940751/memoria-rag-backend/-/merge_requests/1
2. Click "Merge" button
3. **IMPORTANT:** Select "Rebase" or "Fast-forward merge" option
4. Click "Merge"

---

## Automated Script (Quick Method)

For convenience, use the helper script:

```bash
// turbo
python3 scripts/rebase_merge.py --mr-url "https://gitlab.com/rag8940751/memoria-rag-backend/-/merge_requests/1"
```

**What the script does:**
1. Extracts MR number from URL
2. Fetches MR details via GitLab API
3. Checks out source branch
4. Rebases onto target branch
5. Force pushes with --force-with-lease
6. Opens GitLab MR page in browser for final merge

---

## Manual Rebase (Step-by-Step)

### For MR #1: dev_phase_2.5 → develop

```bash
# 1. Ensure you're on feature branch
git checkout dev_phase_2.5

# 2. Fetch latest develop
git fetch origin develop

# 3. Rebase
git rebase origin/develop

# 4. Resolve conflicts (if any)
# ... edit files, then:
# git add .
# git rebase --continue

# 5. Force push
// turbo
git push origin dev_phase_2.5 --force-with-lease

# 6. Merge on GitLab UI (select Rebase option)
```

---

## Troubleshooting

### Conflict During Rebase
```bash
# See conflicting files
git status

# After resolving conflicts
git add <file>
git rebase --continue

# To abort rebase
git rebase --abort
```

### "Force push rejected"
```bash
# Someone else pushed to your branch
# Pull their changes first
git pull origin dev_phase_2.5 --rebase

# Then force push again
git push origin dev_phase_2.5 --force-with-lease
```

### Want to Test Rebase First
```bash
# Create backup branch
git branch dev_phase_2.5_backup

# Try rebase
git rebase origin/develop

# If something goes wrong
git rebase --abort
git checkout dev_phase_2.5_backup
```

---

## Git History Comparison

### ❌ BAD: Merge Commit (default)
```
*   Merge branch 'dev_phase_2.5' into 'develop'
|\  
| * feat: Phase 2.5 - Enterprise GitLab Ingestion
|/  
*   Previous commit
```

### ✅ GOOD: Rebased (linear history)
```
* feat: Phase 2.5 - Enterprise GitLab Ingestion
* Previous commit
* Even older commit
```

---

## Best Practices

1. **Always rebase before creating MR** (keeps MR up-to-date)
2. **Use `--force-with-lease`** (safer than `--force`)
3. **Squash commits if needed** before rebasing (cleaner history)
4. **Never rebase shared branches** (main/develop) - only feature branches
5. **Communicate with team** if force-pushing to shared feature branch

---

## Quick Reference

| Command | Purpose |
|---------|---------|
| `git fetch origin` | Update remote branches |
| `git rebase origin/develop` | Rebase onto develop |
| `git rebase --continue` | Continue after resolving conflicts |
| `git rebase --abort` | Cancel rebase |
| `git push --force-with-lease` | Safe force push |

---

## Related Workflows

- `/devops` - DevOps workflows for testing and deployment
- Standard git workflows in project documentation
