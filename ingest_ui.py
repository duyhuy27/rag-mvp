#!/usr/bin/env python3
"""
Simple UI for Local Folder Ingestion.

Usage:
    streamlit run ingest_ui.py
"""

import asyncio
import streamlit as st
from pathlib import Path
from datetime import datetime
import sys

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from app.services.git_ingestor import GitIngestor
from app.services.embedding_service import get_embedding_service
from app.services.vector_store import get_vector_service
from app.schemas.repo_config import RepoConfig, RepoCategory


st.set_page_config(
    page_title="Team Brain - Local Ingest",
    page_icon="🧠",
    layout="wide"
)

st.title("🧠 Team Brain - Local Folder Ingestion")
st.markdown("---")

# Sidebar for inputs
with st.sidebar:
    st.header("📁 Chọn Folder")
    
    folder_path = st.text_input(
        "Folder Path",
        placeholder="/Users/name/projects/my-repo",
        help="Đường dẫn đầy đủ đến folder cần ingest"
    )
    
    project_tag = st.text_input(
        "Project Tag",
        placeholder="camera-flutter",
        help="Tag để filter trong chat (VD: @camera-flutter)"
    )
    
    description = st.text_area(
        "Description (optional)",
        placeholder="Flutter SDK for camera integration",
        help="Mô tả ngắn gọn về project"
    )
    
    st.markdown("---")
    
    ingest_button = st.button("🚀 Start Ingestion", type="primary", use_container_width=True)


# Main area
if ingest_button:
    if not folder_path or not project_tag:
        st.error("❌ Vui lòng nhập đầy đủ Folder Path và Project Tag!")
    else:
        # Validate path
        repo_path = Path(folder_path)
        if not repo_path.exists():
            st.error(f"❌ Folder không tồn tại: {folder_path}")
        elif not repo_path.is_dir():
            st.error(f"❌ Đây không phải folder: {folder_path}")
        else:
            # Start ingestion
            st.success(f"✅ Folder hợp lệ: {repo_path.name}")
            
            # Progress container
            progress_container = st.container()
            
            with progress_container:
                st.info(f"📂 Processing folder: **{repo_path.name}**")
                
                # Progress bar
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                async def run_ingestion():
                    """Run ingestion with progress updates."""
                    try:
                        # Initialize services
                        status_text.text("🔧 Khởi tạo services...")
                        progress_bar.progress(10)
                        
                        repo_config = RepoConfig(
                            url=str(repo_path),
                            branch="local",
                            category=RepoCategory.MAIN,
                            context_description=description,
                            project_tag=project_tag,
                        )
                        
                        embedding_service = await get_embedding_service()
                        vector_service = await get_vector_service()
                        
                        ingestor = GitIngestor(
                            vector_service=vector_service,
                            embedding_service=embedding_service,
                            repo_config=repo_config,
                        )
                        
                        # Step 1: Process files
                        status_text.text("📂 Đang quét và xử lý files...")
                        progress_bar.progress(30)
                        
                        chunks = ingestor.walk_and_process_files(
                            repo_path=repo_path,
                            repo_name=repo_path.name,
                            branch="local",
                            project_tag=project_tag
                        )
                        
                        if not chunks:
                            st.warning("⚠️ Không tìm thấy file nào để xử lý!")
                            return
                        
                        st.success(f"✅ Đã xử lý {ingestor._stats['files_processed']} files → {len(chunks)} chunks")
                        
                        # Step 2: Generate embeddings
                        status_text.text(f"🧠 Đang tạo embeddings cho {len(chunks)} chunks...")
                        progress_bar.progress(60)
                        
                        texts = [chunk["content"] for chunk in chunks]
                        embeddings = await embedding_service.embed_texts(texts)
                        
                        # Step 3: Store to vector DB
                        status_text.text("💾 Đang lưu vào vector database...")
                        progress_bar.progress(80)
                        
                        chunks_added = await vector_service.add_documents(
                            documents=chunks,
                            dense_vectors=embeddings["dense"],
                            sparse_vectors=embeddings["sparse"],
                        )
                        
                        # Complete
                        progress_bar.progress(100)
                        status_text.text("✅ Hoàn thành!")
                        
                        # Show results
                        st.markdown("---")
                        st.markdown("## 🎉 Kết Quả")
                        
                        col1, col2, col3, col4 = st.columns(4)
                        
                        with col1:
                            st.metric("Files Processed", ingestor._stats['files_processed'])
                        
                        with col2:
                            st.metric("Chunks Created", len(chunks))
                        
                        with col3:
                            st.metric("Chunks Stored", chunks_added)
                        
                        with col4:
                            st.metric("Dart Files", ingestor._stats['dart_files_processed'])
                        
                        st.markdown("---")
                        
                        # Detailed stats
                        with st.expander("📊 Chi tiết"):
                            st.json({
                                "folder": str(repo_path),
                                "project_tag": project_tag,
                                "description": description,
                                "timestamp": datetime.now().isoformat(),
                                "stats": {
                                    "files_processed": ingestor._stats['files_processed'],
                                    "files_skipped_size": ingestor._stats['files_skipped_size'],
                                    "files_skipped_binary": ingestor._stats['files_skipped_binary'],
                                    "files_skipped_encoding": ingestor._stats['files_skipped_encoding'],
                                    "dart_files": ingestor._stats['dart_files_processed'],
                                    "chunks_created": len(chunks),
                                    "chunks_stored": chunks_added,
                                }
                            })
                        
                    except Exception as e:
                        st.error(f"❌ Lỗi: {str(e)}")
                        import traceback
                        with st.expander("🔍 Chi tiết lỗi"):
                            st.code(traceback.format_exc())
                
                # Run async function
                asyncio.run(run_ingestion())

else:
    # Instructions
    st.markdown("""
    ## 📖 Hướng dẫn sử dụng
    
    ### Bước 1: Nhập thông tin ở sidebar bên trái
    - **Folder Path**: Đường dẫn đầy đủ đến folder cần ingest
    - **Project Tag**: Tag để filter trong chat (VD: `camera-flutter`)
    - **Description**: Mô tả ngắn gọn (optional)
    
    ### Bước 2: Click "🚀 Start Ingestion"
    
    ### Bước 3: Đợi quá trình hoàn tất
    - Hệ thống sẽ tự động:
      - Quét và filter files
      - Chunking code với Dart-aware splitter
      - Tạo embeddings
      - Lưu vào Qdrant
    
    ---
    
    ### 💡 Tips
    - **Project Tag**: Nên dùng format: `project-name` (lowercase, dấu gạch ngang)
    - **Dart files**: Sẽ được xử lý đặc biệt với Deep Context Aware chunking
    - **Large repos**: Có thể mất vài phút, chill thôi! ☕
    
    ---
    
    ### 📝 Ví dụ
    ```
    Folder: /Users/huangan/VNPTSpace/new/oh-camerasdk-flutter
    Project Tag: camera-flutter
    Description: Flutter SDK for camera integration
    ```
    """)
    
    # Quick links
    st.markdown("---")
    st.markdown("### 🔗 Quick Actions")
    
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("📁 Open Example: Camera Flutter"):
            st.session_state.folder_path = "/Users/huangan/VNPTSpace/new/oh-camerasdk-flutter"
            st.session_state.project_tag = "camera-flutter"
            st.session_state.description = "Flutter SDK for camera integration"
            st.rerun()
    
    with col2:
        if st.button("📁 Open Example: Camera Android"):
            st.session_state.folder_path = "/Users/huangan/VNPTSpace/new/OHCameraSDK-Android"
            st.session_state.project_tag = "camera-android"
            st.session_state.description = "Android native camera SDK"
            st.rerun()
