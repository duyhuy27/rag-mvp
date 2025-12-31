"""
Document Ingestor Service - Multi-Format Document Processing with AI Extraction.

Supports PDF and Excel files with Project Context Injection.
Uses Instructor + Ollama for stable structured extraction.
"""

import logging
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional

import instructor
import pandas as pd
from langchain_community.document_loaders import PyPDFLoader
from openai import OpenAI
from pydantic import BaseModel, Field

from app.services.embedding_service import get_embedding_service
from app.services.project_service import ProjectMetadata, ProjectService
from app.services.vector_store import get_vector_service

logger = logging.getLogger(__name__)


# === AI Extraction Schema ===


class DocumentEntity(BaseModel):
    """Extracted entity from document with context."""

    entity_type: str = Field(
        description="Type of entity (e.g., 'device', 'api', 'config', 'procedure')"
    )
    name: str = Field(description="Entity name or identifier")
    description: str = Field(description="Detailed description or context")
    keywords: List[str] = Field(
        default_factory=list,
        description="Technical keywords for semantic search",
    )


class DocumentExtraction(BaseModel):
    """Structured extraction result from document."""

    summary: str = Field(description="High-level summary of document content")
    entities: List[DocumentEntity] = Field(
        default_factory=list,
        description="Technical entities extracted from document",
    )


# === DocIngestor Service ===


class DocIngestor:
    """
    Singleton service for multi-format document ingestion.
    
    Supports:
    - PDF files (via PyPDFLoader)
    - Excel files (via pandas)
    - AI-powered extraction (via Instructor + Ollama)
    """

    _instance: Optional["DocIngestor"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        """Initialize AI extraction client."""
        if self._initialized:
            return

        # Instructor client for structured extraction (Stable Mode)
        self.ai_client = instructor.from_openai(
            OpenAI(
                base_url="http://ollama:11434/v1",
                api_key="ollama",  # Dummy key for local Ollama
            ),
            mode=instructor.Mode.JSON,
        )

        self.project_service = ProjectService()
        self._initialized = True
        logger.info("DocIngestor initialized with Instructor AI client")

    async def ingest_file(
        self,
        file_path: str,
        project_tag: str,
        file_content: Optional[bytes] = None,
        skip_ai_extraction: bool = False,
    ) -> Dict:
        """
        Ingest a document file with Project Context.
        
        Args:
            file_path: Path to file or filename
            project_tag: Project identifier (validated against registry)
            file_content: Optional file bytes (for uploaded files)
            skip_ai_extraction: If True, skip AI extraction (faster, for testing)
            
        Returns:
            Dict with ingestion statistics
            
        Raises:
            ValueError: If project_tag is invalid or file format unsupported
        """
        # Validate project
        project = self.project_service.get_project(project_tag)
        if not project:
            raise ValueError(f"Project '{project_tag}' not found in registry")

        logger.info(
            "Ingesting file '%s' for project '%s' (%s)",
            file_path,
            project_tag,
            project.name,
        )

        # Determine file type and parse
        file_ext = Path(file_path).suffix.lower()

        if file_ext == ".pdf":
            text_chunks = await self._parse_pdf(file_path, file_content)
        elif file_ext in [".xlsx", ".xls"]:
            text_chunks = await self._parse_excel(file_path, file_content)
        else:
            raise ValueError(f"Unsupported file format: {file_ext}")

        logger.info("Parsed %d text chunks from %s", len(text_chunks), file_path)

        # AI Extraction with Project Context (optional)
        if skip_ai_extraction:
            extracted_data = DocumentExtraction(
                summary=f"Document from project {project.name}",
                entities=[],
            )
            logger.info("Skipped AI extraction (fast mode)")
        else:
            extracted_data = await self._extract_with_ai(text_chunks, project)

        # Generate embeddings and store
        chunks_stored = await self._store_chunks(
            text_chunks=text_chunks,
            extraction=extracted_data,
            project_tag=project_tag,
            file_path=file_path,
        )

        return {
            "file_path": file_path,
            "project_tag": project_tag,
            "chunks_parsed": len(text_chunks),
            "chunks_stored": chunks_stored,
            "entities_extracted": len(extracted_data.entities),
        }

    async def _parse_pdf(
        self, file_path: str, file_content: Optional[bytes]
    ) -> List[str]:
        """Parse PDF file and return text chunks."""
        if file_content:
            # Save to temp file for PyPDFLoader
            import tempfile

            with tempfile.NamedTemporaryFile(
                suffix=".pdf", delete=False
            ) as temp_file:
                temp_file.write(file_content)
                temp_path = temp_file.name

            loader = PyPDFLoader(temp_path)
            documents = loader.load()

            # Cleanup
            Path(temp_path).unlink()
        else:
            loader = PyPDFLoader(file_path)
            documents = loader.load()

        # Extract text and clean
        chunks = []
        for doc in documents:
            text = doc.page_content.strip()
            if text:
                # Basic cleaning
                text = " ".join(text.split())  # Normalize whitespace
                chunks.append(text)

        return chunks

    async def _parse_excel(
        self, file_path: str, file_content: Optional[bytes]
    ) -> List[str]:
        """Parse Excel file and convert rows to text."""
        if file_content:
            df = pd.read_excel(BytesIO(file_content))
        else:
            df = pd.read_excel(file_path)

        chunks = []
        for _, row in df.iterrows():
            # Convert row to text: "Col A: Val A; Col B: Val B"
            row_text = "; ".join(
                f"{col}: {val}" for col, val in row.items() if pd.notna(val)
            )
            if row_text.strip():
                chunks.append(row_text)

        return chunks

    async def _extract_with_ai(
        self, text_chunks: List[str], project: ProjectMetadata
    ) -> DocumentExtraction:
        """
        Extract structured data using AI with Project Context Injection.
        
        The project description helps AI understand domain-specific terminology.
        """
        # Combine chunks for extraction (limit to avoid token overflow)
        combined_text = "\n\n".join(text_chunks[:10])  # First 10 chunks

        prompt = f"""
Context: This is a document from Project '{project.name}'.
Project Description: {project.description}

Extract technical entities and create a summary from the following document:

{combined_text}

Focus on technical details, configurations, APIs, procedures, and any references
that would be useful for developers working on this project.
"""

        try:
            extraction: DocumentExtraction = self.ai_client.chat.completions.create(
                model="llama3.2:3b",
                messages=[
                    {
                        "role": "system",
                        "content": "You are a technical documentation analyst. Extract structured information from documents.",
                    },
                    {"role": "user", "content": prompt},
                ],
                response_model=DocumentExtraction,
            )

            logger.info(
                "AI extracted %d entities from document", len(extraction.entities)
            )
            return extraction

        except Exception as e:
            logger.warning("AI extraction failed: %s. Using fallback.", e)
            # Fallback: simple extraction
            return DocumentExtraction(
                summary="Document content (AI extraction unavailable)",
                entities=[],
            )

    async def _store_chunks(
        self,
        text_chunks: List[str],
        extraction: DocumentExtraction,
        project_tag: str,
        file_path: str,
    ) -> int:
        """Generate embeddings and store chunks in Qdrant."""
        embedding_service = await get_embedding_service()
        vector_service = await get_vector_service()

        # Generate embeddings (returns dict with 'dense' and 'sparse' keys)
        embeddings = await embedding_service.embed_texts(text_chunks)
        dense_vectors = embeddings["dense"]
        sparse_vectors = embeddings["sparse"]

        # Prepare documents with metadata
        documents = []
        for i, chunk in enumerate(text_chunks):
            documents.append(
                {
                    "content": chunk,
                    "file_path": file_path,
                    "repo_name": "documentation",  # Marker for doc chunks
                    "commit_hash": "N/A",
                    "project_tag": project_tag,  # CRITICAL: Project linkage
                    "repo_category": "main",
                    "ticket_ids": [],
                    "commit_messages": [],
                    "intent_summary": extraction.summary,
                }
            )

        # Store in Qdrant
        await vector_service.add_documents(
            documents=documents,
            dense_vectors=dense_vectors,
            sparse_vectors=sparse_vectors,
        )

        logger.info("Stored %d document chunks in Qdrant", len(documents))
        return len(documents)
