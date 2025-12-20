# Ingestion Module - Xử lý data loading và chunking
from .loaders import load_text_file, load_markdown_file
from .chunkers import chunk_text, smart_chunk

__all__ = ["load_text_file", "load_markdown_file", "chunk_text", "smart_chunk"]
