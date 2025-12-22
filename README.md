# 🚀 RAG Bootcamp Level 1 - Basic RAG CLI

Ứng dụng RAG cơ bản với CLI, hỗ trợ hỏi đáp dựa trên knowledge base.

## 📋 Yêu cầu

- Python 3.10+
- OpenAI API Key (hoặc Ollama cho local LLM)

## ⚡ Cài đặt nhanh

```bash
# 1. Tạo virtual environment
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
# .venv\Scripts\activate   # Windows

# 2. Cài đặt dependencies
pip install -r requirements.txt

# 3. Cấu hình API key trong file .env
# Đã có sẵn, chỉ cần thay OPENAI_API_KEY nếu cần
```

## 🎮 Cách chạy

### Chạy cơ bản (với file mẫu)
```bash
python main.py
```

### Chạy với file knowledge base của bạn
```bash
python main.py --file data/your_document.txt
```

### Xóa data cũ và bắt đầu lại
```bash
python main.py --clear
```

### Bật debug mode (xem source documents)
```bash
python main.py --debug
```

## 💬 Sử dụng trong Chat

Sau khi chạy, bạn có thể:
- Gõ câu hỏi và nhấn Enter
- Gõ `exit` hoặc `quit` để thoát
- Gõ `debug` để bật/tắt hiển thị source documents
- Gõ `clear` để xóa màn hình

### Ví dụ câu hỏi với file mẫu (Lịch sử AI):
```
🧑 Bạn: AI được khai sinh năm nào?
🧑 Bạn: Mùa đông AI là gì?
🧑 Bạn: Deep Blue là gì?
🧑 Bạn: RAG là gì?
```

## 📁 Cấu trúc dự án

```
memoria-rag-mvp_001/
├── main.py              # Entry point chính
├── config/
│   └── settings.py      # Cấu hình centralized
├── src/
│   ├── ingestion/       # Load & chunk documents
│   ├── retrieval/       # Vector store & search
│   └── generation/      # LLM & prompts
├── data/
│   └── dummy_knowledge.txt  # File mẫu để test
├── chroma_db/           # Vector database (tự tạo)
├── .env                 # API keys & settings
└── requirements.txt     # Dependencies
```

## ⚙️ Cấu hình (.env)

| Biến | Mô tả | Mặc định |
|------|-------|----------|
| `DEBUG_MODE` | Hiển thị source documents | `true` |
| `CHUNK_SIZE` | Kích thước chunk (chars) | `500` |
| `RETRIEVAL_TOP_K` | Số docs retrieve | `5` |
| `LLM_MODEL` | Model OpenAI | `gpt-3.5-turbo` |
| `USE_OLLAMA` | Dùng Ollama local | `false` |

## 🔧 Sử dụng Ollama (Local LLM)

```bash
# 1. Cài Ollama: https://ollama.ai
# 2. Pull model
ollama pull llama2

# 3. Cập nhật .env
USE_OLLAMA=true
OLLAMA_MODEL=llama2

# 4. Chạy
python main.py
```
# Test MR 1 - Feature A
