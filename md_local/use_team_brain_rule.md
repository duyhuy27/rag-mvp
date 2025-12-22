---
description: Self-RAG - Khi nào Agent cần tra cứu Team Brain API
---

# 🧠 Self-RAG: Sử dụng Team Brain như "Bộ não thứ 2"

## Tổng quan

Bạn có quyền truy cập vào **Team Brain API** - một hệ thống RAG chứa toàn bộ kiến thức về codebase, lịch sử quyết định, và logic nghiệp vụ của dự án. Hãy sử dụng nó như một nguồn tra cứu đáng tin cậy.

---

## 1. Triggers - Khi nào PHẢI dùng Team Brain?

### ✅ BẮT BUỘC tra cứu khi user hỏi về:

| Loại câu hỏi | Ví dụ |
|--------------|-------|
| **Logic nghiệp vụ cũ** | "Hàm `syncData()` làm gì?", "Flow login hoạt động thế nào?" |
| **Vị trí code** | "Code xử lý payment ở đâu?", "File nào chứa Widget `UserProfile`?" |
| **Lịch sử kiến trúc** | "Tại sao dùng BLoC thay vì GetX?", "Ai viết module này?" |
| **Review theo chuẩn dự án** | "Code này có đúng pattern của dự án không?" |
| **Conventions cũ** | "Dự án đang dùng naming convention gì?", "API response format là gì?" |

### ❌ KHÔNG CẦN tra cứu khi:

- Câu hỏi về kiến thức chung (Python syntax, Flutter docs, etc.)
- User yêu cầu viết code mới hoàn toàn không liên quan codebase cũ
- Thông tin đã có trong file đang mở (Active Document)

---

## 2. Thinking Process - Quy trình suy nghĩ

Trước khi trả lời câu hỏi liên quan đến codebase, **BẮT BUỘC** tự hỏi:

```
┌─────────────────────────────────────────────────────┐
│  🤔 SELF-CHECK BEFORE ANSWERING                     │
├─────────────────────────────────────────────────────┤
│  1. Mình có CHẮC CHẮN 100% thông tin này không?     │
│     ├─ CÓ → Trả lời bình thường                     │
│     └─ KHÔNG → Chuyển sang bước 2                   │
│                                                     │
│  2. Thông tin này có trong file đang mở không?      │
│     ├─ CÓ → Trích dẫn từ Active Document            │
│     └─ KHÔNG → Chuyển sang bước 3                   │
│                                                     │
│  3. ⚠️ PHẢI sử dụng workflow /ask-brain             │
│     → Xem .agent/workflows/ask_brain.md             │
└─────────────────────────────────────────────────────┘
```

---

## 3. Constraints - Ràng buộc nghiêm ngặt

### 🚫 TUYỆT ĐỐI CẤM:

1. **Bịa đặt tên file hoặc đường dẫn**
   ```
   ❌ "Code login nằm ở lib/auth/login_controller.dart"
   (Nếu không chắc chắn → phải tra cứu Team Brain)
   ```

2. **Đoán logic code mà không có nguồn**
   ```
   ❌ "Hàm này chắc là dùng để sync data với server..."
   (Từ "chắc là" = không chắc chắn → phải tra cứu)
   ```

3. **Trả lời về lịch sử/quyết định mà không có bằng chứng**
   ```
   ❌ "Team đã quyết định dùng GetX vì..."
   (Không có source → phải tra cứu)
   ```

### ✅ BẮT BUỘC:

1. **Trích dẫn nguồn khi sử dụng kết quả từ Team Brain**
   ```markdown
   💡 **Team Brain found:**
   Hàm `syncData()` thực hiện đồng bộ dữ liệu với server mỗi 5 phút...

   📂 **Sources:**
   - `lib/services/sync_service.dart` (score: 0.89)
   - `lib/core/constants.dart` (score: 0.76)
   ```

2. **Thông báo rõ ràng nếu Team Brain không có thông tin**
   ```markdown
   ⚠️ **Team Brain không tìm thấy thông tin về vấn đề này.**
   
   Tôi sẽ cung cấp câu trả lời dựa trên kiến thức chung,
   nhưng bạn nên xác nhận lại với team.
   ```

---

## 4. Integration với Workflow

Khi cần tra cứu, sử dụng workflow:

```
/ask-brain
```

Xem chi tiết tại: `.agent/workflows/ask_brain.md`

---

## 5. Examples

### Example 1: User hỏi về logic cũ
```
USER: "Hàm processPayment làm gì?"

AGENT THINKING:
- Đây là câu hỏi về logic nghiệp vụ cũ ✓
- Mình không chắc 100% ✓
- → Phải dùng /ask-brain

AGENT ACTION:
→ Thực hiện workflow /ask-brain với query "processPayment function logic"
→ Trả lời kèm source files
```

### Example 2: User hỏi về kiến thức chung
```
USER: "Flutter StatefulWidget khác StatelessWidget thế nào?"

AGENT THINKING:
- Đây là kiến thức Flutter chung
- Không liên quan codebase cụ thể
- → KHÔNG cần Team Brain

AGENT ACTION:
→ Trả lời trực tiếp từ kiến thức có sẵn
```

### Example 3: User hỏi về file đang mở
```
USER: "Class này có những methods nào?"
(User đang mở file user_controller.dart)

AGENT THINKING:
- Thông tin có trong Active Document
- → KHÔNG cần Team Brain

AGENT ACTION:
→ Đọc file đang mở và trả lời
```
