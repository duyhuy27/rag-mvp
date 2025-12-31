"""
Document Ingestion API - Multi-Format Document Upload with Project Context.

Provides endpoints for:
- Document ingestion (PDF, Excel)
- Knowledge base reset (Admin)
"""

import logging
import subprocess
from typing import Dict

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.services.doc_ingestor import DocIngestor

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/ingest", tags=["document_ingestion"])


@router.post("/doc")
async def ingest_document(
    file: UploadFile = File(..., description="Document file (PDF or Excel)"),
    project_tag: str = Form(..., description="Project identifier"),
) -> Dict:
    """
    Ingest a document file with Project Context.
    
    Args:
        file: Uploaded file (PDF or Excel)
        project_tag: Project tag (must exist in registry)
        
    Returns:
        Ingestion statistics
        
    Raises:
        HTTPException 400: Invalid project or unsupported file format
        HTTPException 500: Ingestion error
    """
    try:
        # Validate file extension
        allowed_extensions = [".pdf", ".xlsx", ".xls"]
        file_ext = "." + file.filename.split(".")[-1].lower()
        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format: {file_ext}. Allowed: {allowed_extensions}",
            )

        # Read file content
        file_content = await file.read()

        # Ingest using DocIngestor
        ingestor = DocIngestor()
        result = await ingestor.ingest_file(
            file_path=file.filename,
            project_tag=project_tag,
            file_content=file_content,
        )

        logger.info(
            "Document ingestion successful: %s -> %s", file.filename, project_tag
        )
        return {
            "status": "success",
            "message": f"Ingested {result['chunks_stored']} chunks from {file.filename}",
            "details": result,
        }

    except ValueError as e:
        logger.warning("Validation error in document ingestion: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Document ingestion failed: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/admin/reset")
async def reset_knowledge_base() -> Dict:
    """
    Reset knowledge base by deleting and re-creating Qdrant collection.
    
    WARNING: This will delete ALL existing vectors and metadata.
    
    Returns:
        Reset confirmation
    """
    try:
        logger.warning("Admin reset requested - deleting all knowledge")

        # Execute reset script
        result = subprocess.run(
            ["python", "scripts/reset_knowledge.py"],
            capture_output=True,
            text=True,
            check=True,
        )

        logger.info("Reset script output: %s", result.stdout)
        return {
            "status": "success",
            "message": "Knowledge base reset complete. Ready for fresh ingestion.",
        }

    except subprocess.CalledProcessError as e:
        logger.error("Reset script failed: %s", e.stderr)
        raise HTTPException(
            status_code=500, detail=f"Reset failed: {e.stderr}"
        )
    except Exception as e:
        logger.error("Reset knowledge base failed: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")
