## 1. Problem
Các hệ thống RAG thông thường (LangChain default, Dify) không hiệu quả với Mobile Super Apps vì:
1.  **Context Fracture (Gãy ngữ cảnh UI/Logic):** Chunking mặc định cắt ngang Widget Tree hoặc logic Native, làm mất ngữ nghĩa.
2.  **The "Bridge" Disconnect:** AI không hiểu mối liên hệ giữa file Dart (Flutter) và file Kotlin/Swift (Native). Nó coi là 2 thế giới tách biệt -> Không thể trace bug xuyên platform.
3.  **Authentication Hell:** Không thể ingest code từ GitLab Enterprise private với kiến trúc bảo mật khắt khe.

---

## 2. Solutions (Vũ khí & Thuật toán)

### A. Hybrid Search Architecture (Dense + Sparse Fusion)
*   **Vấn đề:** Vector Search (Dense) rất giỏi hiểu ý ("tìm code xử lý lỗi") nhưng rất tệ trong việc tìm chính xác tên biến/hàm đặc thù (VD: `startPaymentTransactionV2`). Dense model thường coi các tên biến lạ là nhiễu hoặc hallucinations.
*   **Giải pháp (Algorithm):** **BM25 (Best Matching 25)** kết hợp Dense Embedding.
    *   **Tại sao BM25?** BM25 dựa trên **TF-IDF Probabilistic Model**. Nó tính toán frequency của từ khoá trong document và nghịch đảo frequency trong toàn bộ corpus.
        *   -> Nó "phạt" các từ xuất hiện quá nhiều (như `import`, `function`, `return`).
        *   -> Nó "thưởng" cực đậm cho các từ hiếm (Unique Identifiers) như `vnpt_pay_sdk`. Đây là điều Vector thuần túy không làm được.
    *   **Triển khai (How):**
        1.  **Dense:** Sinh vector 1024-dim bằng model `voyage-code-3` (Semantic Space).
        2.  **Sparse:** Sinh vector thưa (30k-dim) bằng thuật toán BM25/SPLADE (Token Matching Space).
        3.  **Fusion:** Dùng **Reciprocal Rank Fusion (RRF)**: $Score = \frac{1}{k + rank_{dense}} + \frac{1}{k + rank_{sparse}}$. Đảm bảo kết quả vừa khớp ngữ nghĩa, vừa trúng từ khóa.

### B. Bridge Intelligence (Cross-Platform Graph)
*   **Vấn đề:** "Điểm mù" giữa Flutter và Native. AI không biết `MethodChannel` gọi đi đâu.
*   **Cơ chế hoạt động (Mechanism):** **Metadata Injection & Graph Linking**.
    1.  **Extraction Phase (Regex Heuristics):**
        *   Flutter Parser: `RegExp(r"MethodChannel\(['\"](.*?)['\"]\)")` -> Extract Channel ID (VD: `sdk_payment`).
        *   Native Parser: `RegExp(r"if \(call.method == ['\"](.*?)['\"]\)")` -> Extract Method Name.
    2.  **Injection Phase:** Lưu các extracted keys này vào trường `payload.bridge_keys` trong Qdrant.
    3.  **Retrieval Phase:** Khi query có chứa keyword liên quan bridge (VD: "thanh toán"), hệ thống tự động filter: `must_match(bridge_keys)`.
    *   **Kết quả:** Tạo ra một "Knowledge Graph" ảo liên kết 2 file code hoàn toàn khác nhau về mặt syntax nhưng cùng flow nghiệp vụ.

### C. Mobile-First Context-Aware Chunking
*   **Vấn đề:** AST (Abstract Syntax Tree) Parser quá chậm và phức tạp cho Multi-Language. Fixed-size chunking (LangChain default) lại cắt cụt logic `build()`.
*   **Giải pháp:** **Semantic Heuristic Splitting**.
    *   **Tại sao?** Code Mobile (Flutter/Swift) có cấu trúc lồng nhau sâu (Deep Nesting) nhưng rất quy củ về Indentation và Class definition.
    *   **Triển khai (How):** Custom `RecursiveCharacterTextSplitter` với bộ Separators được tinh chỉnh riêng cho Dart:
        1.  Level 1 (Highest): `\nclass ` (Tách theo Class).
        2.  Level 2: `\n  Method(` (Tách theo hàm top-level).
        3.  Level 3: `\n    return` (Tách theo logic block).
        *   **Config:** `CHUNK_SIZE=2000` tokens. Đây là "Magic Number" đủ để cover 95% các Widget `build()` method của dự án Flutter, đảm bảo AI nhìn thấy toàn bộ UI Tree trong 1 chunk.

### D. Secure Enterprise Ingestion (Runtime Injection)
*   **Vấn đề:** Bảo mật. Không thể lưu token vào DB, không thể hardcode vào URL.
*   **Cơ chế (Mechanism):** **Ephemeral Credential Injection**.
    1.  User cung cấp Token -> Lưu encrypted trong RAM (hoặc ENV), không persist xuống Disk.
    2.  Khi gọi `git clone`:
        *   URL gốc: `https://gitlab.vnpt.vn/repo.git`
        *   Runtime Process: Inject `https://oauth2:{TOKEN}@gitlab.vnpt.vn/repo.git` trực tiếp vào `subprocess` call.
    3.  Lệnh `git` thực thi xong -> Xóa ngay dấu vết trong memory.
    *   **Hiệu quả:** Vượt qua lớp bảo mật Enterprise (SSO/LDAP) mà Zero-Footprint về credential.

### E. Intelligent Incremental Engine (Git Diff Strategy)
*   **Vấn đề:** Hiệu năng. Re-index 10GB code mất 4 tiếng.
*   **Giải pháp:** **Git Hash Comparison**.
    *   **How:** Hệ thống lưu Map: `{file_path: last_commit_hash}`.
    *   Khi Ingest lần N: Chạy `git diff --name-only OLD_HASH..NEW_HASH`.
    *   Chỉ xử lý danh sách file trả về (VD: 5 files).
    *   **Tốc độ:** Giảm từ 4 tiếng -> 3 giây.

### F. Local Git Intelligence (Hiểu "Tại Sao")
*   **Vấn đề:** Code chỉ cho biết "Làm gì", không cho biết "Tại sao làm thế" (Business Context).
*   **Giải pháp:** Hệ thống đọc cả **Git Commit Messages & History**. AI hiểu được: *"Dòng code này được thêm vào fix lỗi crash hôm 22/01"* -> Trả lời câu hỏi "Tại sao lại có đoạn check null này?" rõ ràng hơn.

### G. Documentation-Code Cross-Referencing (Nạp chéo kiến thức)
*   **Chiến thuật:** Ingest song song cả Source Code và Technical Docs (`.md`, `README.md`).
*   **Logic:** Chunking Docs bằng `MarkdownHeaderSplitter` (giữ cấu trúc Header).
*   **Cross-link:** Khi Retrieve, AI lấy cả Code (Implementation) và Doc (Specification).
    *   Doc nói: "Flow login phải có bước kiểm tra OTP".
    *   Code nói: "Hàm login đang thiếu đoạn check OTP".
    *   Result: AI phát hiện discrepancy (sai lệch) giữa tài liệu và thực tế.

---

## 3. System Architecture & Model Stack (Cấu trúc & Mô hình)

### A. Asynchronous Backend Core
*   **Framework:** FastAPI (Python 3.10) với kiến trúc **Non-blocking I/O**.
*   **Task Management:** Sử dụng `FastAPI.BackgroundTasks` kết hợp custom `TaskManager` (In-memory Queue).
    *   **Zero-Block:** User bấm "Ingest" -> Server trả về `task_id` ngay lập tức.
    *   **Worker:** Process chạy ngầm (Clone -> Chunk -> Embed -> Index)
    *   **State Tracking:** Real-time progress update qua API polling.

### B. SOTA Model Stack (State-of-the-Art)
1.  **Embedding Model:** `voyage-code-3` (Voyage AI).
    *   Top Leaderboard MTEB.
    *   Context: 32k tokens 
    *   Dim: 1024 
2.  **LLM Engine:** `x-ai/grok-beta` (hoặc `grok-code-fast`).
    *   Logic Reasoning vượt trội so với GPT-3.5/4-mini ở các tác vụ code logic phức tạp.
    *   Khả năng "connect the dots" (nối điểm dữ liệu rời rạc) cực tốt cho bài toán Bridge Intelligence.

### C. System Prompt Architecture (Persona Engineering)
*   xây dựng **Dynamic Persona Injection**.
*   **Core Persona:** "Bridge Intelligence" - Senior Architect có khả năng đọc code đa ngôn ngữ.
*   **Constraint Enforcement:**
    *   *Rule 1:* "Chỉ trả lời dựa trên context được cung cấp." -> Chống Hallucination (Bịa code).
    *   *Rule 2:* "Nếu thấy thiếu file Native, hãy yêu cầu Ingest thêm." -> Proactive feedback.
    *   *Rule 3:* "Giải thích logic theo luồng nghiệp vụ (Business Flow), không giải thích cú pháp."
*   **Template:**
    ```text
    Role: Senior Mobile Architect (Flutter/Native Expert)
    Context: {chunk_1_flutter} + {chunk_2_kotlin} + {chunk_3_docs}
    Task: Trace payment flow from UI to Gateway.
    Output: Sequence Diagram description...
    ```
