"""
Data Loaders Module - Đọc và xử lý các loại file khác nhau

Module này chịu trách nhiệm:
1. Đọc file từ disk (text, markdown)
2. Xử lý encoding issues
3. Trả về nội dung đã được chuẩn hóa
"""

import os
import logging
from pathlib import Path
from typing import Optional

# Cấu hình logging để debug
logger = logging.getLogger(__name__)


class LoaderError(Exception):
    """Exception cơ sở cho các lỗi liên quan đến data loading."""
    pass


class FileNotFoundError(LoaderError):
    """Lỗi khi không tìm thấy file."""
    pass


class EmptyFileError(LoaderError):
    """Lỗi khi file rỗng hoặc không có nội dung hợp lệ."""
    pass


def load_text_file(file_path: str, encoding: str = "utf-8") -> str:
    """
    Đọc nội dung từ file text thuần (.txt).
    
    First Principles:
    - File text là dạng đơn giản nhất, không có formatting
    - Cần xử lý đúng encoding để tránh lỗi Unicode
    - Chuẩn hóa line endings (\r\n → \n) để xử lý đồng nhất
    
    Args:
        file_path: Đường dẫn đến file cần đọc
        encoding: Encoding của file (mặc định UTF-8 vì phổ biến nhất)
    
    Returns:
        Nội dung file dạng string đã được chuẩn hóa
        
    Raises:
        FileNotFoundError: Khi file không tồn tại
        EmptyFileError: Khi file rỗng
    """
    path = Path(file_path)
    
    # Edge case 1: File không tồn tại
    if not path.exists():
        logger.error(f"File không tồn tại: {file_path}")
        raise FileNotFoundError(f"Không tìm thấy file: {file_path}")
    
    # Edge case 2: Đường dẫn là thư mục, không phải file
    if path.is_dir():
        logger.error(f"Đường dẫn là thư mục, không phải file: {file_path}")
        raise LoaderError(f"Đường dẫn là thư mục: {file_path}")
    
    try:
        with open(path, "r", encoding=encoding) as f:
            content = f.read()
    except UnicodeDecodeError:
        # Fallback: Thử đọc với encoding khác nếu UTF-8 thất bại
        # Đây là pattern phổ biến khi xử lý file từ nhiều nguồn khác nhau
        logger.warning(f"UTF-8 decode failed, trying latin-1: {file_path}")
        with open(path, "r", encoding="latin-1") as f:
            content = f.read()
    
    # Chuẩn hóa line endings (Windows → Unix style)
    content = content.replace("\r\n", "\n")
    
    # Edge case 3: File rỗng
    if not content.strip():
        logger.warning(f"File rỗng hoặc chỉ chứa whitespace: {file_path}")
        raise EmptyFileError(f"File rỗng: {file_path}")
    
    logger.info(f"Đã load file thành công: {file_path} ({len(content)} characters)")
    return content


def load_markdown_file(file_path: str) -> str:
    """
    Đọc nội dung từ file Markdown (.md).
    
    First Principles:
    - Markdown file về bản chất cũng là text, nhưng có cấu trúc
    - Giữ nguyên format Markdown để chunker có thể tận dụng cấu trúc headers
    - Headers (#, ##, ###) là ranh giới tự nhiên tốt để chunking
    
    Args:
        file_path: Đường dẫn đến file .md
        
    Returns:
        Nội dung Markdown dạng string
        
    Note:
        Hiện tại xử lý giống text file, nhưng tách riêng để dễ mở rộng
        sau này (ví dụ: parse YAML frontmatter, extract metadata)
    """
    # Tái sử dụng logic từ load_text_file
    # Tách riêng function để sau này có thể thêm xử lý đặc biệt cho Markdown
    content = load_text_file(file_path)
    
    # TODO: Level 2 - Thêm xử lý YAML frontmatter
    # TODO: Level 2 - Extract metadata từ headers
    
    return content


def detect_file_type(file_path: str) -> str:
    """
    Tự động detect loại file dựa trên extension.
    
    Args:
        file_path: Đường dẫn file
        
    Returns:
        Loại file: 'text', 'markdown', hoặc 'unknown'
    """
    path = Path(file_path)
    extension = path.suffix.lower()
    
    # Mapping extension → file type
    # Có thể mở rộng thêm các loại file khác
    type_mapping = {
        ".txt": "text",
        ".md": "markdown",
        ".markdown": "markdown",
    }
    
    return type_mapping.get(extension, "unknown")


def load_document(file_path: str) -> str:
    """
    Smart loader - Tự động chọn loader phù hợp dựa trên loại file.
    
    Đây là entry point chính mà client code nên sử dụng.
    Tự động detect file type và gọi loader tương ứng.
    
    Args:
        file_path: Đường dẫn đến file cần load
        
    Returns:
        Nội dung file dạng string
        
    Raises:
        LoaderError: Khi không hỗ trợ loại file
    """
    file_type = detect_file_type(file_path)
    
    if file_type == "text":
        return load_text_file(file_path)
    elif file_type == "markdown":
        return load_markdown_file(file_path)
    else:
        raise LoaderError(f"Không hỗ trợ loại file: {file_path}")
