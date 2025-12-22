---
description: Workflow để tra cứu Team Brain API
---

# /ask-brain

Workflow để tra cứu kiến thức từ Team Brain RAG API.

---

## 🎯 Dual-Source Strategy

| Source | Branch | Dùng khi |
|--------|--------|----------|
| **Team Brain API** | `develop` (stable) | Tra cứu logic đã merge, kiến trúc đã review |
| **Local Codebase** | `dev_phase_2.5` (dev) | Code mới nhất, chưa merge vào develop |

**Quy trình:**
1. Hỏi Team Brain trước (kiến thức stable)
2. Nếu cần code mới nhất → đọc trực tiếp local files
3. Ghi chú rõ nguồn nào được sử dụng

**Re-sync Team Brain khi develop được update:**
```bash
curl -X POST http://localhost:8000/api/v1/ingest/git \
  -H "Content-Type: application/json" \
  -d '{"repo_url": "https://gitlab.com/rag8940751/memoria-rag-backend.git", "branch": "develop"}'
```

---

## Khi nào sử dụng?

- Khi cần tra cứu thông tin về codebase mà không chắc chắn
- Khi user hỏi về logic nghiệp vụ, vị trí code, hoặc lịch sử kiến trúc
- Xem thêm triggers tại: `.agent/rules/use_team_brain.md`

---

## Steps

### Step 1: Phân tích câu hỏi và trích xuất keywords

Từ câu hỏi của user, xác định:
- **Primary keywords:** Tên hàm, class, module được đề cập
- **Context keywords:** Loại thao tác (login, payment, sync, etc.)
- **Intent:** Mục đích tra cứu (tìm vị trí, hiểu logic, review code)

Ví dụ:
```
USER: "Hàm syncData trong SyncService làm gì?"

Keywords extracted:
- Primary: syncData, SyncService
- Context: sync, data
- Intent: understand logic

Query: "syncData SyncService function logic implementation"
```

### Step 2: Gọi Team Brain API

// turbo
```bash
curl -s -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"query": "$EXTRACTED_QUERY", "top_k": 5}'
```

**Lưu ý:**
- Thay `$EXTRACTED_QUERY` bằng query đã xử lý ở Step 1
- Sử dụng `-s` (silent) để output sạch hơn
- `top_k: 5` để lấy 5 sources liên quan nhất

### Step 3: Parse JSON Response

Response format từ API:
```json
{
  "answer": "Nội dung câu trả lời từ LLM...",
  "sources": [
    {
      "content": "Code snippet...",
      "source": "git",
      "file_path": "lib/services/sync_service.dart",
      "score": 0.89,
      "metadata": {...}
    },
    ...
  ],
  "model": "google/gemini-2.0-flash-exp:free"
}
```

Trích xuất:
- `answer`: Câu trả lời chính
- `sources[].file_path`: Danh sách file nguồn
- `sources[].score`: Điểm liên quan (0-1)

### Step 4: Format câu trả lời

Sử dụng template sau để trả lời user:

```markdown
💡 **Team Brain found:**

[Nội dung từ trường `answer`, có thể paraphrase cho phù hợp context]

---

📂 **Sources:**
- `[file_path_1]` (relevance: [score_1])
- `[file_path_2]` (relevance: [score_2])
- ...

---

💬 **Additional context:** [Nếu cần bổ sung thêm từ kiến thức của Agent]
```

---

## Complete Example

### Input
```
USER: "Flow authentication của app hoạt động thế nào?"
```

### Step 1: Extract Keywords
```
Primary: authentication, auth, login
Context: flow, process
Intent: understand architecture

Query: "authentication flow login process implementation"
```

### Step 2: API Call
```bash
curl -s -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"query": "authentication flow login process implementation", "top_k": 5}'
```

### Step 3: Parse Response
```json
{
  "answer": "Authentication flow sử dụng Firebase Auth kết hợp với JWT token. User login qua FirebaseAuthService, sau đó token được lưu vào SecureStorage...",
  "sources": [
    {"file_path": "lib/services/firebase_auth_service.dart", "score": 0.92},
    {"file_path": "lib/core/auth/auth_controller.dart", "score": 0.87},
    {"file_path": "lib/utils/secure_storage.dart", "score": 0.75}
  ]
}
```

### Step 4: Final Response
```markdown
💡 **Team Brain found:**

Authentication flow của app sử dụng **Firebase Auth** kết hợp với **JWT token**:

1. User đăng nhập qua `FirebaseAuthService`
2. Token được lưu vào `SecureStorage` để sử dụng cho các request sau
3. `AuthController` quản lý state đăng nhập toàn app

---

📂 **Sources:**
- `lib/services/firebase_auth_service.dart` (relevance: 0.92)
- `lib/core/auth/auth_controller.dart` (relevance: 0.87)
- `lib/utils/secure_storage.dart` (relevance: 0.75)

---

💬 **Additional context:** Bạn có thể xem thêm flow chi tiết trong file `auth_controller.dart` - đây là nơi xử lý logic chính của authentication.
```

---

## Error Handling

### Nếu API không respond:
```markdown
⚠️ **Team Brain API không phản hồi.**

Có thể server chưa được khởi động. Hãy chạy:
\`\`\`bash
docker-compose up -d
\`\`\`

Hoặc kiểm tra: `curl http://localhost:8000/health`
```

### Nếu không tìm thấy kết quả liên quan:
```markdown
⚠️ **Team Brain không tìm thấy thông tin liên quan.**

Có thể:
1. Thông tin này chưa được index vào hệ thống
2. Query cần được điều chỉnh với keywords khác

Tôi sẽ cố gắng trả lời dựa trên kiến thức chung, nhưng bạn nên xác nhận lại với team.
```

---

## Notes

- API endpoint: `http://localhost:8000/api/v1/chat`
- Đảm bảo Docker containers đang chạy trước khi gọi API
- Luôn trích dẫn sources trong câu trả lời
- Nếu score < 0.5, cảnh báo user về độ tin cậy thấp
