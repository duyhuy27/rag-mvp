#!/usr/bin/env python3
"""Quick test: Re-ingest one repo and test Adaptive Context"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.git_ingestor import GitIngestor
from app.services.embedding_service import init_embedding_service
from app.services.vector_store import init_vector_service
from app.schemas.repo_config import RepoConfig, RepoCategory
from app.core.config import get_settings

async def main():
    settings = get_settings()
    
    # Initialize services
    print("🔧 Initializing services...")
    vector_service = await init_vector_service(settings)
    embedding_service = await init_embedding_service(settings)
    
    # Re-ingest oh-camerasdk-flutter with absolute_file_path
    repo_path = Path("/Users/huangan/VNPTSpace/new/oh-camerasdk-flutter")
    
    print(f"\n📥 Re-ingesting: {repo_path.name}")
    print("   This will add absolute_file_path metadata")
    
    repo_config = RepoConfig(
        url=str(repo_path),
        branch="local",
        category=RepoCategory.MAIN,
        context_description="Flutter Camera SDK with absolute paths",
        project_tag="camera-sdk-flutter",
    )
    
    ingestor = GitIngestor(
        vector_service=vector_service,
        embedding_service=embedding_service,
        repo_config=repo_config,
    )
    
    # Use walk_and_process_files then index
    chunks = await ingestor.walk_and_process_files(
        repo_path=repo_path,
        repo_name=repo_path.name,
        branch="local",
        project_tag="camera-sdk-flutter",
    )
    
    # Generate embeddings and index
    texts = [chunk["content"] for chunk in chunks]
    embeddings = await embedding_service.embed_texts(texts)
    
    chunks_added = await vector_service.add_documents(
        documents=chunks,
        dense_vectors=embeddings["dense"],
        sparse_vectors=embeddings["sparse"],
    )
    
    result = {"chunks_added": chunks_added}
    
    print(f"\n✅ Done: {result.get('chunks_added', 0)} chunks with absolute paths")
    print("\n🧪 Now test with deep-search query!")

if __name__ == "__main__":
    asyncio.run(main())
