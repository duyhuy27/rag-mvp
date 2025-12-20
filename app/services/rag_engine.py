"""
RAG Engine Service Module.

Provides LangChain-based RAG pipeline for retrieval-augmented generation.
Uses OpenRouter for LLM access with configurable models.
"""

import logging
from typing import Any, Dict, List, Optional

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import Settings, get_settings
from app.core.exceptions import RAGEngineException

# Configure module logger
logger = logging.getLogger(__name__)

# Default prompt template for RAG
SYSTEM_PROMPT = """Bạn là một trợ lý AI thông minh. Hãy sử dụng thông tin từ context được cung cấp để trả lời câu hỏi của người dùng một cách chính xác và hữu ích.

Nếu không tìm thấy thông tin phù hợp trong context, hãy nói rõ rằng bạn không có đủ thông tin để trả lời.

Hãy trả lời bằng tiếng Việt nếu câu hỏi bằng tiếng Việt, hoặc tiếng Anh nếu câu hỏi bằng tiếng Anh."""


class RAGEngine:
    """
    RAG Engine for retrieval-augmented generation.

    This class orchestrates the RAG pipeline including:
    - LLM-based response generation using OpenRouter
    - Prompt template management

    Attributes:
        settings: Application settings for configuration.
        llm: ChatOpenAI instance connected to OpenRouter.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        """
        Initialize the RAG Engine.

        Args:
            settings: Optional Settings instance. If not provided,
                     will use the global settings.
        """
        self.settings = settings or get_settings()
        self._llm: Optional[ChatOpenAI] = None
        self._initialized = False

    async def initialize(self) -> None:
        """
        Initialize the LLM connection.

        Sets up ChatOpenAI with OpenRouter configuration.

        Raises:
            RAGEngineException: If LLM initialization fails.
        """
        if self._initialized:
            logger.debug("RAGEngine already initialized")
            return

        try:
            # Use the model from settings, defaulting to free Gemini model
            model = self.settings.llm_model
            if not model or model == "anthropic/claude-3-haiku":
                model = "google/gemini-2.0-flash-exp:free"

            logger.info("Initializing RAGEngine with model: %s", model)

            self._llm = ChatOpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=self.settings.openrouter_api_key,
                model=model,
                temperature=0.3,
                max_tokens=1000,
            )

            self._initialized = True
            logger.info("RAGEngine initialized successfully")

        except Exception as e:
            logger.error("Failed to initialize RAGEngine: %s", str(e))
            raise RAGEngineException(
                message="Failed to initialize RAG Engine",
                details={"error": str(e)},
            ) from e

    @property
    def llm(self) -> ChatOpenAI:
        """
        Get the LLM instance.

        Returns:
            ChatOpenAI: The configured LLM instance.

        Raises:
            RAGEngineException: If LLM is not initialized.
        """
        if self._llm is None:
            raise RAGEngineException(
                message="RAGEngine not initialized",
                details={"action": "Call initialize() before using"},
            )
        return self._llm

    async def generate_answer(
        self,
        query: str,
        context_chunks: List[str],
    ) -> str:
        """
        Generate an answer based on the query and context chunks.

        Uses the configured LLM to generate a response based on the
        provided context and user query.

        Args:
            query: The user's question.
            context_chunks: List of relevant text chunks from retrieval.

        Returns:
            str: The generated answer text.

        Raises:
            RAGEngineException: If answer generation fails.
        """
        if not self._initialized:
            raise RAGEngineException(
                message="RAGEngine not initialized",
                details={"action": "Call initialize() before using"},
            )

        try:
            # Build the context string from chunks
            context = "\n\n---\n\n".join(context_chunks) if context_chunks else ""

            # Create the prompt
            if context:
                user_prompt = f"""Dựa vào context sau đây:

{context}

Hãy trả lời câu hỏi: {query}"""
            else:
                user_prompt = f"""Không có context được cung cấp. Hãy trả lời câu hỏi dựa trên kiến thức chung: {query}"""

            # Create messages
            messages = [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]

            logger.debug(
                "Generating answer for query: %s (context chunks: %d)",
                query[:100],
                len(context_chunks),
            )

            # Call the LLM
            response = await self.llm.ainvoke(messages)
            answer = response.content

            logger.debug("Generated answer: %s...", str(answer)[:100])

            return str(answer)

        except Exception as e:
            logger.error("Failed to generate answer: %s", str(e))
            raise RAGEngineException(
                message="Failed to generate answer",
                details={"query": query[:100], "error": str(e)},
            ) from e

    async def retrieve_and_generate(
        self,
        query: str,
        context_filter: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Perform RAG: retrieve relevant documents and generate response.

        Note: This method is a simplified version for backwards compatibility.
        The full RAG pipeline is handled in the chat endpoint.

        Args:
            query: The user's query string.
            context_filter: Optional filter conditions for retrieval.

        Returns:
            Dict containing 'answer', 'sources', and metadata.
        """
        # This method is kept for backwards compatibility
        # The full RAG pipeline is now in the chat endpoint
        logger.warning(
            "retrieve_and_generate is deprecated. Use chat endpoint for full RAG."
        )

        try:
            answer = await self.generate_answer(query, [])
            return {
                "answer": answer,
                "sources": [],
                "model": self.settings.llm_model,
            }
        except RAGEngineException:
            raise
        except Exception as e:
            logger.error("retrieve_and_generate failed: %s", str(e))
            raise RAGEngineException(
                message="RAG pipeline failed",
                details={"error": str(e)},
            ) from e


# Global instance for dependency injection
_rag_engine: Optional[RAGEngine] = None


async def get_rag_engine() -> RAGEngine:
    """
    Get the global RAGEngine instance.

    Returns:
        RAGEngine: The global RAG engine instance.

    Raises:
        RAGEngineException: If engine is not initialized.
    """
    global _rag_engine
    if _rag_engine is None:
        raise RAGEngineException(
            message="RAGEngine not initialized",
            details={"action": "Ensure app startup completes successfully"},
        )
    return _rag_engine


async def init_rag_engine(settings: Optional[Settings] = None) -> RAGEngine:
    """
    Initialize the global RAGEngine instance.

    Should be called during application startup.

    Args:
        settings: Optional Settings instance.

    Returns:
        RAGEngine: The initialized RAG engine.
    """
    global _rag_engine
    _rag_engine = RAGEngine(settings)
    await _rag_engine.initialize()
    return _rag_engine


async def shutdown_rag_engine() -> None:
    """
    Shutdown the global RAGEngine instance.

    Should be called during application shutdown.
    """
    global _rag_engine
    if _rag_engine is not None:
        logger.info("Shutting down RAGEngine")
        _rag_engine = None
