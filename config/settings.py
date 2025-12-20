"""
Settings Module - Centralized Configuration
"""
import os
from pathlib import Path
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()

@dataclass
class Settings:
    """Application settings với sensible defaults."""
    
    # Debug mode: hiển thị source documents
    debug_mode: bool = field(default_factory=lambda: os.getenv("DEBUG_MODE", "true").lower() == "true")
    
    # Chunking: chunk_size=500 ≈ 100-125 tokens, overlap 10%
    chunk_size: int = field(default_factory=lambda: int(os.getenv("CHUNK_SIZE", "500")))
    chunk_overlap: int = field(default_factory=lambda: int(os.getenv("CHUNK_OVERLAP", "50")))
    
    # Vector Store
    chroma_persist_dir: str = field(default_factory=lambda: os.getenv("CHROMA_PERSIST_DIR", "./chroma_db"))
    collection_name: str = field(default_factory=lambda: os.getenv("COLLECTION_NAME", "rag_documents"))
    
    # Retrieval: top_k=5 là balance tốt
    retrieval_top_k: int = field(default_factory=lambda: int(os.getenv("RETRIEVAL_TOP_K", "5")))
    
    # LLM Settings
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-3.5-turbo"))
    llm_temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.3")))
    llm_max_tokens: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_TOKENS", "1000")))
    use_ollama: bool = field(default_factory=lambda: os.getenv("USE_OLLAMA", "false").lower() == "true")
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "llama2"))
    
    # Data paths
    data_dir: str = field(default_factory=lambda: os.getenv("DATA_DIR", "./data"))
    
    def __post_init__(self):
        Path(self.chroma_persist_dir).mkdir(parents=True, exist_ok=True)
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)

def get_settings() -> Settings:
    return Settings()
