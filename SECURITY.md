# Bảo mật / Security

## 🔐 File không được commit

- **`.env`** – Chứa API keys, tokens. **KHÔNG BAO GIỜ** commit file này.
- **`.env.local`**, **`.env.production`** – Các biến môi trường nhạy cảm.

## Cấu hình trước khi chạy

```bash
cp .env.example .env
# Chỉnh sửa .env với API keys thực của bạn
```

## Biến môi trường cần thiết

| Biến | Mô tả |
|------|-------|
| `OPENAI_API_KEY` hoặc `OPENROUTER_API_KEY` | LLM inference |
| `VOYAGE_API_KEY` | Embeddings (nếu dùng Voyage AI) |
| `GITLAB_TOKEN` | GitLab API (ingest private repos) |
| `NEO4J_PASSWORD` | Neo4j (override default nếu cần) |

## Nếu đã vô tình commit secret

1. Revoke/rotate token ngay trên provider (OpenAI, GitLab, Voyage AI…).
2. Xóa secret khỏi lịch sử git (ví dụ dùng `git filter-branch` hoặc BFG Repo-Cleaner).
