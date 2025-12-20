#!/usr/bin/env python3
"""
RAG Bootcamp Level 1 - Basic RAG CLI Application (FREE TIER & PRIVACY FIRST)

Stack công nghệ:
================
- Embedding: HuggingFaceEmbeddings (all-MiniLM-L6-v2) - Local, miễn phí
- LLM: OpenRouter API (google/gemini-2.0-flash-exp:free) - Miễn phí
- Vector Store: ChromaDB - Local, miễn phí

Lợi ích:
========
1. Không tốn tiền OpenAI API
2. Embedding chạy offline → bảo mật dữ liệu
3. Test logic RAG trước khi scale lên paid tier

Usage:
    python main.py                    # Chạy với default file
    python main.py --file myfile.txt  # Chạy với file cụ thể
    python main.py --clear            # Xóa vector store và bắt đầu lại
"""

import sys
import os
import logging
import argparse
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Thêm project root vào path để import modules
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

# ============================================================
# KIỂM TRA BIẾN MÔI TRƯỜNG BẮT BUỘC
# ============================================================
def check_required_env_vars():
    """
    Kiểm tra các biến môi trường bắt buộc.
    Dừng chương trình nếu thiếu biến quan trọng.
    """
    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
    
    if not openrouter_api_key or openrouter_api_key.strip() == "":
        print("=" * 60)
        print("❌ LỖI: Thiếu biến môi trường OPENROUTER_API_KEY")
        print("=" * 60)
        print()
        print("Hướng dẫn khắc phục:")
        print("1. Truy cập https://openrouter.ai/ và đăng ký tài khoản")
        print("2. Lấy API Key từ Dashboard")
        print("3. Thêm vào file .env:")
        print()
        print("   OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxxxxxxxxxxxxxxxx")
        print()
        print("=" * 60)
        sys.exit(1)
    
    # Kiểm tra key có khoảng trắng thừa không
    if openrouter_api_key != openrouter_api_key.strip():
        print("⚠️  CẢNH BÁO: OPENROUTER_API_KEY có khoảng trắng thừa. Đang tự động loại bỏ...")
        os.environ["OPENROUTER_API_KEY"] = openrouter_api_key.strip()

# Chạy kiểm tra ngay khi import module
check_required_env_vars()

# ============================================================
# IMPORTS SAU KHI KIỂM TRA ENV VARS
# ============================================================
from config.settings import get_settings
from src.ingestion.loaders import load_document, LoaderError
from src.ingestion.chunkers import smart_chunk, TextChunk
from src.retrieval.vectorstore import VectorStore
from src.generation.prompts import RAGPromptTemplate

# Import LangChain components cho Free Tier stack
try:
    from langchain_huggingface import HuggingFaceEmbeddings
except ImportError:
    print("❌ LỖI: Thiếu thư viện langchain-huggingface")
    print("   Chạy: pip install langchain-huggingface sentence-transformers")
    sys.exit(1)

try:
    from langchain_openai import ChatOpenAI
except ImportError:
    print("❌ LỖI: Thiếu thư viện langchain-openai")
    print("   Chạy: pip install langchain-openai")
    sys.exit(1)

# ============================================================
# DEBUG MODE: Bật để xem source documents khi trả lời
# ============================================================
DEBUG_MODE = True

# Cấu hình logging
logging.basicConfig(
    level=logging.INFO if DEBUG_MODE else logging.WARNING,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================
# FREE TIER CONFIGURATION
# ============================================================

# HuggingFace Embedding Model (Local, Free)
EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# OpenRouter Configuration
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MODEL = "xiaomi/mimo-v2-flash:free"

# Khởi tạo Embedding Model (lazy loading)
_embedding_model = None

def get_embedding_model() -> HuggingFaceEmbeddings:
    """
    Lấy hoặc tạo HuggingFace Embedding Model.
    
    Model: all-MiniLM-L6-v2
    - Kích thước: ~80MB
    - Dimensions: 384
    - Chất lượng tốt cho semantic search
    - Chạy local, không cần API key
    
    Returns:
        HuggingFaceEmbeddings instance
    """
    global _embedding_model
    
    if _embedding_model is None:
        print(f"🔧 Đang tải embedding model: {EMBEDDING_MODEL}...")
        _embedding_model = HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL,
            model_kwargs={'device': 'cpu'},  # Dùng CPU cho tương thích cao
            encode_kwargs={'normalize_embeddings': True}  # Normalize cho cosine similarity
        )
        print(f"   ✅ Đã tải embedding model thành công")
    
    return _embedding_model


def get_llm() -> ChatOpenAI:
    """
    Tạo ChatOpenAI client trỏ về OpenRouter.
    
    Model: google/gemini-2.0-flash-exp:free
    - Miễn phí hoàn toàn
    - Context window lớn
    - Hiệu suất tốt cho RAG
    
    Returns:
        ChatOpenAI instance cấu hình cho OpenRouter
    """
    api_key = os.getenv("OPENROUTER_API_KEY").strip()
    
    llm = ChatOpenAI(
        base_url=OPENROUTER_BASE_URL,
        api_key=api_key,
        model=OPENROUTER_MODEL,
        temperature=0.3,
        max_tokens=1000,
        # Headers bổ sung cho OpenRouter
        default_headers={
            "HTTP-Referer": "http://localhost",  # Required by OpenRouter
            "X-Title": "Memoria RAG MVP"
        }
    )
    
    return llm


def load_and_chunk(file_path: str) -> list[TextChunk]:
    """
    Load và chunk một file document.
    
    Args:
        file_path: Đường dẫn đến file cần load
        
    Returns:
        Danh sách TextChunk objects
    """
    settings = get_settings()
    
    print(f"\n📄 Đang load file: {file_path}")
    
    try:
        # Step 1: Load document
        content = load_document(file_path)
        print(f"   ✅ Loaded: {len(content)} ký tự")
        
        # Step 2: Chunk document
        chunks = smart_chunk(
            text=content,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            source=Path(file_path).name
        )
        print(f"   ✅ Chunked: {len(chunks)} chunks")
        
        # Debug: Hiển thị preview các chunks
        if DEBUG_MODE and chunks:
            print("\n   📋 Preview chunks:")
            for i, chunk in enumerate(chunks[:3]):
                preview = chunk.content[:100].replace('\n', ' ')
                print(f"      [{i}] {preview}...")
        
        return chunks
        
    except LoaderError as e:
        print(f"   ❌ Lỗi: {e}")
        return []


def setup_vector_db(chunks: list[TextChunk], clear_existing: bool = False) -> VectorStore:
    """
    Khởi tạo và populate Vector Store với chunks.
    
    Note: Sử dụng HuggingFace Embeddings (local) thay vì ChromaDB default.
    
    Args:
        chunks: Danh sách chunks cần lưu
        clear_existing: True để xóa data cũ trước khi thêm mới
        
    Returns:
        VectorStore instance đã được populate
    """
    settings = get_settings()
    
    print(f"\n💾 Khởi tạo Vector Store...")
    
    # Khởi tạo VectorStore
    vector_store = VectorStore(
        collection_name=settings.collection_name,
        persist_directory=settings.chroma_persist_dir
    )
    
    # Xóa data cũ nếu được yêu cầu
    if clear_existing:
        print("   🗑️  Xóa data cũ...")
        vector_store.clear()
    
    # Kiểm tra xem đã có data chưa
    existing_count = vector_store.count()
    if existing_count > 0 and not clear_existing:
        print(f"   ℹ️  Đã có {existing_count} documents trong store")
        print("   ℹ️  Sử dụng --clear để xóa và bắt đầu lại")
        return vector_store
    
    # Thêm chunks mới
    if chunks:
        added = vector_store.add_chunks(chunks)
        print(f"   ✅ Đã thêm {added} chunks vào Vector Store")
    
    return vector_store


def retrieve_context(
    query: str,
    vector_store: VectorStore,
    top_k: int = 5
) -> list[dict]:
    """
    Tìm kiếm context phù hợp cho query.
    
    Args:
        query: Câu hỏi của user
        vector_store: VectorStore instance
        top_k: Số kết quả tối đa
        
    Returns:
        List of search results với content và metadata
    """
    results = vector_store.search(query, top_k=top_k)
    
    if DEBUG_MODE and results:
        print(f"\n🔍 Tìm thấy {len(results)} documents liên quan:")
        for i, r in enumerate(results):
            similarity = 1 - r['distance']
            preview = r['content'][:80].replace('\n', ' ')
            print(f"   [{i+1}] (Similarity: {similarity:.2%}) {preview}...")
    
    return results


def generate_answer(query: str, context_results: list[dict]) -> str:
    """
    Generate câu trả lời từ LLM dựa trên context.
    
    Sử dụng OpenRouter API với model miễn phí.
    
    Args:
        query: Câu hỏi của user
        context_results: Kết quả từ retrieval
        
    Returns:
        Câu trả lời từ LLM
    """
    # Build prompt với context
    prompt = RAGPromptTemplate.build_prompt(
        question=query,
        search_results=context_results,
        prompt_type="basic"
    )
    
    if DEBUG_MODE:
        print(f"\n📝 Sending prompt to LLM ({OPENROUTER_MODEL})...")
    
    try:
        # Sử dụng LangChain ChatOpenAI trỏ về OpenRouter
        llm = get_llm()
        response = llm.invoke(prompt)
        
        # response là AIMessage object, lấy content
        return response.content
        
    except Exception as e:
        logger.error(f"LLM Error: {e}")
        return f"❌ Lỗi khi gọi LLM: {e}"


def chat_loop(vector_store: VectorStore) -> None:
    """
    Vòng lặp chat cho phép hỏi liên tục.
    
    Commands đặc biệt:
    - 'exit' hoặc 'quit': Thoát chương trình
    - 'clear': Xóa màn hình
    - 'debug': Toggle debug mode
    """
    global DEBUG_MODE
    settings = get_settings()
    
    print("\n" + "="*60)
    print("🤖 RAG Assistant - FREE TIER (OpenRouter + HuggingFace)")
    print("="*60)
    print(f"📚 Knowledge Base: {vector_store.count()} documents")
    print(f"🧠 Embedding: {EMBEDDING_MODEL} (Local)")
    print(f"🔧 LLM: {OPENROUTER_MODEL} (Free)")
    print(f"🐛 Debug Mode: {'ON' if DEBUG_MODE else 'OFF'}")
    print("-"*60)
    print("💡 Gõ 'exit' để thoát, 'debug' để toggle debug mode")
    print("="*60)
    
    while True:
        try:
            # Nhận input từ user
            query = input("\n🧑 Bạn: ").strip()
            
            # Xử lý commands đặc biệt
            if not query:
                continue
            if query.lower() in ['exit', 'quit', 'q']:
                print("\n👋 Tạm biệt! Hẹn gặp lại.")
                break
            if query.lower() == 'debug':
                DEBUG_MODE = not DEBUG_MODE
                print(f"🐛 Debug Mode: {'ON' if DEBUG_MODE else 'OFF'}")
                continue
            if query.lower() == 'clear':
                print("\033[H\033[J")  # Clear screen
                continue
            
            # RAG Pipeline: Retrieve → Generate
            # Step 1: Retrieve relevant context
            context_results = retrieve_context(
                query=query,
                vector_store=vector_store,
                top_k=settings.retrieval_top_k
            )
            
            # Step 2: Generate answer
            answer = generate_answer(query, context_results)
            
            # Step 3: Display answer
            print(f"\n🤖 Assistant: {answer}")
            
            # Debug: Show source documents
            if DEBUG_MODE and context_results:
                print("\n📚 Source Documents:")
                for i, r in enumerate(context_results[:3]):
                    source = r['metadata'].get('source', 'unknown')
                    print(f"   [{i+1}] {source}")
                    
        except KeyboardInterrupt:
            print("\n\n👋 Đã ngắt. Tạm biệt!")
            break
        except Exception as e:
            print(f"\n❌ Lỗi: {e}")
            if DEBUG_MODE:
                import traceback
                traceback.print_exc()


def main():
    """Entry point chính của ứng dụng."""
    
    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description="RAG Bootcamp Level 1 - FREE TIER (OpenRouter + HuggingFace)"
    )
    parser.add_argument(
        "--file", "-f",
        default="data/dummy_knowledge.txt",
        help="Đường dẫn đến file knowledge base"
    )
    parser.add_argument(
        "--clear", "-c",
        action="store_true",
        help="Xóa vector store cũ và bắt đầu lại"
    )
    parser.add_argument(
        "--debug", "-d",
        action="store_true",
        help="Bật debug mode"
    )
    args = parser.parse_args()
    
    global DEBUG_MODE
    if args.debug:
        DEBUG_MODE = True
    
    print("🚀 RAG Bootcamp Level 1 - FREE TIER Starting...")
    print(f"   🧠 Embedding: {EMBEDDING_MODEL} (Local, Free)")
    print(f"   🔧 LLM: {OPENROUTER_MODEL} (OpenRouter, Free)")
    
    # Preload embedding model
    get_embedding_model()
    
    # Step 1: Load và chunk document
    file_path = Path(PROJECT_ROOT) / args.file
    chunks = load_and_chunk(str(file_path))
    
    if not chunks and not args.clear:
        print("⚠️  Không load được chunks mới, sử dụng data trong vector store")
    
    # Step 2: Setup Vector Store
    vector_store = setup_vector_db(chunks, clear_existing=args.clear)
    
    if vector_store.count() == 0:
        print("❌ Vector Store rỗng. Hãy load ít nhất một document.")
        return
    
    # Step 3: Start chat loop
    chat_loop(vector_store)


if __name__ == "__main__":
    main()
