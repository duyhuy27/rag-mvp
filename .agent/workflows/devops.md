---
description: DevOps workflows for RAG Backend development
---

# DevOps Workflows

## /test-ingest

**Mục tiêu:** Test API nạp code từ Git repository.

### Steps:

// turbo
1. Gửi request POST đến endpoint `/api/v1/ingest/git`:

```bash
curl -X POST http://localhost:8000/api/v1/ingest/git \
  -H "Content-Type: application/json" \
  -d '{
    "repo_url": "https://github.com/flutter/samples",
    "branch": "main"
  }'
```

**Expected Response:**
- Status: `200 OK`
- Body chứa `chunks_count` và `message`

---

## /check-logs

**Mục tiêu:** Xem log API container nhanh (follow mode).

### Steps:

// turbo
1. Xem 50 dòng log cuối và theo dõi real-time:

```bash
docker logs --tail 50 -f team-brain-api
```

**Lưu ý:** Nhấn `Ctrl+C` để thoát follow mode.

---

## /rebuild

**Mục tiêu:** Rebuild và restart containers khi sửa code hoặc cài thêm thư viện.

### Steps:

// turbo
1. Stop containers, rebuild images, và start lại:

```bash
docker-compose down && docker-compose up --build -d
```

**Lưu ý:**
- Flag `--build` bắt buộc khi thay đổi `requirements.txt` hoặc `Dockerfile`
- Flag `-d` chạy detached mode (background)

---

## Quick Reference

| Workflow | Command | Use Case |
|----------|---------|----------|
| `/test-ingest` | `curl POST /ingest/git` | Test Git ingestion API |
| `/check-logs` | `docker logs -f` | Debug API issues |
| `/rebuild` | `docker-compose up --build` | Apply code changes |
