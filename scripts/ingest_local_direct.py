#!/usr/bin/env python3
"""
Direct Local Folder Ingestion - No API, No Waiting!

Usage:
    python3 ingest_local_direct.py /path/to/folder "Project Tag" "Description"

Example:
    python3 ingest_local_direct.py /Users/huangan/VNPTSpace/new/oh-camerasdk-flutter "camera-flutter" "Flutter SDK"
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.git_ingestor import GitIngestor
from app.services.embedding_service import init_embedding_service, get_embedding_service
from app.services.vector_store import init_vector_service, get_vector_service
from app.services.neo4j_ingestor import Neo4jIngestor
from app.core.neo4j_driver import Neo4jDriver
from app.schemas.repo_config import RepoConfig, RepoCategory
from app.core.config import get_settings


async def ingest_local_folder(
    folder_path: str,
    project_tag: str,
    description: str = ""
):
    """
    Ingest local folder directly - NO API calls!
    
    Args:
        folder_path: Path to local folder
        project_tag: Project tag for metadata
        description: Optional description
    """
    repo_path = Path(folder_path)
    
    if not repo_path.exists():
        print(f"❌ Folder không tồn tại: {folder_path}")
        return
    
    if not repo_path.is_dir():
        print(f"❌ Đây không phải folder: {folder_path}")
        return
    
    repo_name = repo_path.name
    
    print("\n" + "="*80)
    print(f"🚀 BẮT ĐẦU INGEST LOCAL FOLDER")
    print("="*80)
    print(f"📁 Folder: {folder_path}")
    print(f"🏷️  Project Tag: {project_tag}")
    print(f"📝 Description: {description or '(không có)'}")
    print(f"⏰ Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80 + "\n")
    
    # Create repo config
    repo_config = RepoConfig(
        url=str(repo_path),
        branch="local",
        category=RepoCategory.MAIN,
        context_description=description,
        project_tag=project_tag,
    )
    
    # Initialize services
    print("🔧 Khởi tạo services...")
    settings = get_settings()
    
    # Init vector service first
    vector_service = await init_vector_service(settings)
    print("   ✅ Vector service initialized")
    
    # Init embedding service
    embedding_service = await init_embedding_service(settings)
    print("   ✅ Embedding service initialized")
    
    # Create ingestor
    ingestor = GitIngestor(
        vector_service=vector_service,
        embedding_service=embedding_service,
        repo_config=repo_config,
    )
    
    # Step 1: Walk and process files
    print(f"\n📂 Đang quét folder: {repo_name}")
    print("   (Filtering, chunking, extracting metadata...)\n")
    
    chunks = ingestor.walk_and_process_files(
        repo_path=repo_path,
        repo_name=repo_name,
        branch="local",
        project_tag=project_tag
    )
    
    if not chunks:
        print("⚠️  Không tìm thấy file nào để xử lý!")
        return
    
    print(f"\n✅ Đã xử lý xong:")
    print(f"   📄 Files: {ingestor._stats['files_processed']}")
    print(f"   🧩 Chunks: {len(chunks)}")
    print(f"   🎯 Dart files: {ingestor._stats['dart_files_processed']}")
    
    # Step 2: Generate embeddings
    print(f"\n🧠 Đang tạo embeddings cho {len(chunks)} chunks...")
    texts = [chunk["content"] for chunk in chunks]
    embeddings = await embedding_service.embed_texts(texts)
    print("   ✅ Embeddings created!")
    
    # Step 3: Store to Qdrant
    print(f"\n💾 [1/2] Đang lưu vào Qdrant (Vector Database)...")
    chunks_added = await vector_service.add_documents(
        documents=chunks,
        dense_vectors=embeddings["dense"],
        sparse_vectors=embeddings["sparse"],
    )
    print(f"   ✅ Stored {chunks_added} chunks to Qdrant")
    
    # Step 4: Store to Neo4j (Graph Database)
    print(f"\n🕸️  [2/2] Đang lưu vào Neo4j (Graph Database)...")
    nodes_created = 0
    relationships_created = 0
    try:
        # Initialize Neo4j
        neo4j_driver = Neo4jDriver(
            uri=settings.neo4j_uri,
            user=settings.neo4j_user,
            password=settings.neo4j_password,
        )
        # Test connection
        health = await neo4j_driver.health_check()
        print(f"   ✅ Neo4j connected")
        
        # Ingest chunks to Neo4j using simplified approach
        # Group chunks by file
        files_data = {}
        for chunk in chunks:
            file_path = chunk.get("file_path")
            if file_path not in files_data:
                files_data[file_path] = {
                    "repo_name": chunk.get("repo_name"),
                    "language": chunk.get("language"),
                    "project_tag": chunk.get("project_tag"),
                    "bridge_keys": set(),
                    "imports": set(),
                    "definitions": set(),
                }
            
            # Aggregate metadata from all chunks of this file
            if chunk.get("bridge_keys"):
                files_data[file_path]["bridge_keys"].update(chunk["bridge_keys"])
            if chunk.get("imported_modules"):
                files_data[file_path]["imports"].update(chunk["imported_modules"])
            if chunk.get("defined_symbols"):
                files_data[file_path]["definitions"].update(chunk["defined_symbols"])
        
        # Create File nodes and relationships
        for file_path, metadata in files_data.items():
            # Create File node
            await neo4j_driver.execute_query(
                """
                MERGE (f:File {path: $path})
                SET f.repo_name = $repo_name,
                    f.language = $language,
                    f.project_tag = $project_tag
                RETURN f
                """,
                {
                    "path": file_path,
                    "repo_name": metadata["repo_name"],
                    "language": metadata["language"],
                    "project_tag": metadata["project_tag"],
                }
            )
            nodes_created += 1
            
            # Create Symbol nodes and DEFINES relationships
            for symbol in metadata["definitions"]:
                await neo4j_driver.execute_query(
                    """
                    MERGE (s:Symbol {name: $name, file_path: $file_path})
                    SET s.project_tag = $project_tag
                    WITH s
                    MATCH (f:File {path: $file_path})
                    MERGE (f)-[:DEFINES]->(s)
                    """,
                    {
                        "name": symbol,
                        "file_path": file_path,
                        "project_tag": metadata["project_tag"],
                    }
                )
                nodes_created += 1
                relationships_created += 1
            
            # Create BridgeKey nodes and CALLS relationships
            for bridge_key in metadata["bridge_keys"]:
                await neo4j_driver.execute_query(
                    """
                    MERGE (b:BridgeKey {name: $name})
                    SET b.project_tag = $project_tag
                    WITH b
                    MATCH (f:File {path: $file_path})
                    MERGE (f)-[:CALLS]->(b)
                    """,
                    {
                        "name": bridge_key,
                        "file_path": file_path,
                        "project_tag": metadata["project_tag"],
                    }
                )
                nodes_created += 1
                relationships_created += 1
            
            # Create Module nodes and IMPORTS relationships
            for module in metadata["imports"]:
                await neo4j_driver.execute_query(
                    """
                    MERGE (m:Module {name: $name})
                    WITH m
                    MATCH (f:File {path: $file_path})
                    MERGE (f)-[:IMPORTS]->(m)
                    """,
                    {
                        "name": module,
                        "file_path": file_path,
                    }
                )
                nodes_created += 1
                relationships_created += 1
        
        print(f"   ✅ Created {nodes_created} nodes")
        print(f"   ✅ Created {relationships_created} relationships")
        
        # Close Neo4j connection
        await neo4j_driver.close()
        
    except Exception as e:
        print(f"   ⚠️  Neo4j ingestion warning: {e}")
        print("   ℹ️  Continuing without graph data...")
        import traceback
        print(f"   Debug: {traceback.format_exc()[:300]}")
    
    print(f"\n{'='*80}")
    print("🎉 HOÀN THÀNH!")
    print("="*80)
    print(f"✅ Vector Database (Qdrant): {chunks_added} chunks")
    print(f"✅ Graph Database (Neo4j): {nodes_created} nodes, {relationships_created} edges")
    print(f"\n📊 File Stats:")
    print(f"   - Files processed: {ingestor._stats['files_processed']}")
    print(f"   - Files skipped (size): {ingestor._stats['files_skipped_size']}")
    print(f"   - Files skipped (binary): {ingestor._stats['files_skipped_binary']}")
    print(f"   - Dart files: {ingestor._stats['dart_files_processed']}")
    print("="*80 + "\n")


def main():
    """Main entry point."""
    if len(sys.argv) < 3:
        print("\n❌ Thiếu tham số!")
        print("\nCách dùng:")
        print("  python3 ingest_local_direct.py <folder_path> <project_tag> [description]\n")
        print("Ví dụ:")
        print('  python3 ingest_local_direct.py /Users/name/project "my-project" "Project description"\n')
        sys.exit(1)
    
    folder_path = sys.argv[1]
    project_tag = sys.argv[2]
    description = sys.argv[3] if len(sys.argv) > 3 else ""
    
    # Run async
    asyncio.run(ingest_local_folder(folder_path, project_tag, description))


if __name__ == "__main__":
    main()
