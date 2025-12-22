---
description: Rebase and merge GitLab Merge Request with clean history
---

# 🔀 Git Flow - Single Source of Truth

> **Luồng Git duy nhất cho dự án.** Mọi thao tác push/merge đều qua `ops/` scripts.

---

## 🚀 Push Code Changes

```bash
# // turbo
source .venv/bin/activate && python ops/push.py "feat: your commit message"
```

**Script tự động:**
1. Detect branch → Block protected branches (develop/main)
2. `git add .` + `git commit`
3. `git fetch origin develop`
4. `git rebase origin/develop` (conflict → stop + hướng dẫn)
5. `git push --force-with-lease`
6. Output MR creation URL

---

## 🔀 Merge MR

```bash
# // turbo
source .venv/bin/activate && python ops/merge.py <MR_ID>
```

**Script tự động:**
1. GET MR info từ GitLab API
2. Check `diverged_commits_count`
3. Nếu diverged > 0 → PUT `/rebase`
4. Poll until `rebase_in_progress: false`
5. PUT `/merge` với `merge_when_pipeline_succeeds=True`

---

## ⚠️ Conflict Resolution

Nếu `ops/push.py` báo conflict:

```bash
# 1. Mở file, resolve markers (<<<<, ====, >>>>)
# 2. Stage resolved files
git add .

# 3. Continue rebase
git rebase --continue

# 4. Re-run push
source .venv/bin/activate && python ops/push.py "feat: your message"
```

Abort nếu cần: `git rebase --abort`

---

## 🚫 FORBIDDEN

```bash
# ❌ NEVER do these manually!
git push origin <branch>
git merge <branch>
git push -f origin <branch>
```

---

## 📋 Environment

Required in `.env`:
```
GITLAB_URL=https://gitlab.com
GITLAB_TOKEN=glpat-xxxx
GITLAB_PROJECT_ID=namespace/project
```
