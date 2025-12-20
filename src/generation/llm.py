"""
LLM Integration Module - Tương tác với Language Models

First Principles - LLM trong RAG:
=================================

LLM (Large Language Model) là "bộ não" của hệ thống RAG:
1. Nhận input: prompt đã được xây dựng với context
2. Generate output: câu trả lời dựa trên context + kiến thức có sẵn
3. Với proper prompting: ưu tiên context hơn kiến thức có sẵn

Các tham số quan trọng:
=======================
- temperature: Độ "sáng tạo" của output
  + 0: Deterministic, luôn chọn token có xác suất cao nhất
  + 0.3: Ít biến thiên, phù hợp cho factual tasks
  + 0.7-1.0: Sáng tạo hơn, phù hợp cho creative tasks
  
- max_tokens: Giới hạn độ dài output
  + Quá ngắn: Câu trả lời bị cắt
  + Quá dài: Tốn tiền, có thể lan man
  
- top_p (nucleus sampling): Chọn tokens từ top p% xác suất
  + Thường dùng một trong hai: temperature HOẶC top_p

Model Options:
==============
- OpenAI API: GPT-4, GPT-3.5-turbo (cloud, tốn phí)
- Ollama: Llama2, Mistral (local, miễn phí)
- Anthropic: Claude (cloud, tốn phí)
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Exception cho các lỗi liên quan đến LLM."""
    pass


def generate_response(
    prompt: str,
    model: str = "gpt-3.5-turbo",
    temperature: float = 0.3,
    max_tokens: int = 1000,
    use_ollama: bool = False
) -> str:
    """
    Generate response từ LLM dựa trên prompt.
    
    Hỗ trợ 2 backends:
    1. OpenAI API (cloud) - Cần OPENAI_API_KEY
    2. Ollama (local) - Cần cài đặt Ollama
    
    Args:
        prompt: Complete prompt string (đã bao gồm context)
        model: Tên model
               - OpenAI: "gpt-3.5-turbo", "gpt-4"
               - Ollama: "llama2", "mistral", "mixtral"
        temperature: 0-1, độ sáng tạo
                    Với RAG factual, nên dùng 0.1-0.3
        max_tokens: Giới hạn output
        use_ollama: True để dùng Ollama thay vì OpenAI
        
    Returns:
        Generated response string
        
    Raises:
        LLMError: Khi có lỗi từ LLM API
        
    Tại sao temperature = 0.3?
    - Đủ thấp để output consistent và factual
    - Đủ cao để không quá robotics
    - Trade-off tốt giữa accuracy và naturalness
    """
    if not prompt or not prompt.strip():
        raise LLMError("Empty prompt provided")
    
    if use_ollama:
        return _generate_with_ollama(prompt, model, temperature, max_tokens)
    else:
        return _generate_with_openai(prompt, model, temperature, max_tokens)


def _generate_with_openai(
    prompt: str,
    model: str,
    temperature: float,
    max_tokens: int
) -> str:
    """
    Generate response sử dụng OpenAI API.
    
    Yêu cầu:
    - Cài đặt: pip install openai
    - Set environment variable: OPENAI_API_KEY
    """
    try:
        from openai import OpenAI
    except ImportError:
        raise LLMError(
            "OpenAI package chưa được cài đặt. "
            "Chạy: pip install openai"
        )
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LLMError(
            "OPENAI_API_KEY chưa được set. "
            "Hãy tạo file .env với nội dung: OPENAI_API_KEY=your_key_here"
        )
    
    try:
        client = OpenAI(api_key=api_key)
        
        # Chat completion API
        # Messages format: system, user, assistant
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "Bạn là trợ lý AI hữu ích, trả lời chính xác dựa trên thông tin được cung cấp."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        # Trích xuất response text
        result = response.choices[0].message.content
        
        # Log token usage để theo dõi chi phí
        if hasattr(response, 'usage'):
            logger.info(
                f"OpenAI API usage: "
                f"prompt_tokens={response.usage.prompt_tokens}, "
                f"completion_tokens={response.usage.completion_tokens}"
            )
        
        return result
        
    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        raise LLMError(f"OpenAI API call failed: {e}") from e


def _generate_with_ollama(
    prompt: str,
    model: str,
    temperature: float,
    max_tokens: int
) -> str:
    """
    Generate response sử dụng Ollama (local LLM).
    
    Yêu cầu:
    - Cài đặt Ollama: https://ollama.ai
    - Pull model: ollama pull llama2
    - Ollama server đang chạy (mặc định port 11434)
    
    Ưu điểm của Ollama:
    - Miễn phí, chạy local
    - Không cần internet
    - Data privacy (không gửi data ra ngoài)
    
    Nhược điểm:
    - Cần GPU mạnh để chạy tốt
    - Model nhỏ hơn OpenAI → chất lượng thấp hơn
    """
    try:
        import requests
    except ImportError:
        raise LLMError(
            "Requests package chưa được cài đặt. "
            "Chạy: pip install requests"
        )
    
    ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")
    
    try:
        response = requests.post(
            f"{ollama_url}/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "options": {
                    "temperature": temperature,
                    "num_predict": max_tokens
                },
                "stream": False
            },
            timeout=120  # Ollama có thể chậm với model lớn
        )
        
        if response.status_code != 200:
            raise LLMError(f"Ollama API error: {response.text}")
        
        result = response.json()
        return result.get("response", "")
        
    except requests.exceptions.ConnectionError:
        raise LLMError(
            f"Không thể kết nối đến Ollama tại {ollama_url}. "
            "Hãy đảm bảo Ollama đang chạy: ollama serve"
        )
    except Exception as e:
        logger.error(f"Ollama error: {e}")
        raise LLMError(f"Ollama call failed: {e}") from e
