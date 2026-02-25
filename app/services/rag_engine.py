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
from app.core.prompts import MEMORIA_SYSTEM_PROMPT, CHAT_PROMPT_TEMPLATE

# Configure module logger
logger = logging.getLogger(__name__)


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
            # Use the model from settings (or fallback to Claude Haiku)
            model = self.settings.llm_model or "anthropic/claude-3-haiku"
            
            logger.info("Initializing RAGEngine with model: %s", model)

            self._llm = ChatOpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=self.settings.openrouter_api_key,
                model=model,
                temperature=self.settings.llm_temperature,  # From .env config
                max_tokens=self.settings.llm_max_tokens,    # From .env config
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
        flow_type_hint: Optional[str] = None,
    ) -> str:
        """
        Generate an answer based on the query and context chunks.

        Uses the configured LLM to generate a response based on the
        provided context and user query.

        Args:
            query: The user's question.
            context_chunks: List of relevant text chunks from retrieval.
            flow_type_hint: Optional detected flow type (e.g. 'bridge',
                'be_first_notify') to guide the LLM's analysis structure.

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
            context = "\n\n---\n\n".join(context_chunks) if context_chunks else "No context provided."

            # Build flow type hint for prompt
            hint_text = "Not detected (analyze context to determine flow type)"
            if flow_type_hint:
                _FLOW_TYPE_LABELS = {
                    "bridge": "Bridge (Flutter → MethodChannel camera → Native SDK)",
                    "be_first_notify": "BE-first + notify (API Backend trước → thành công → channel báo Native refresh)",
                    "direct_sdk": "Direct SDK (Controller → Session/SDK trực tiếp)",
                    "api_only": "API-only (HTTP/Repository, không liên quan Native SDK)",
                    "navigation_or_onehome": "Navigation (channel onehome cho navigation/UI control)",
                }
                hint_text = _FLOW_TYPE_LABELS.get(flow_type_hint, flow_type_hint)

            # Use MEMORIA architecture prompt template
            user_prompt = CHAT_PROMPT_TEMPLATE.format(
                context=context,
                query=query,
                flow_type_hint=hint_text,
            )

            # Create messages with MEMORIA System Prompt
            messages = [
                SystemMessage(content=MEMORIA_SYSTEM_PROMPT),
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
