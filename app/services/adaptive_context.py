"""
Adaptive Context Loading Service.

Intelligently decides whether to load full file or just chunks based on:
- File size (small files <500 lines → load entire file)
- Result score (high confidence >0.8 → load full context)

Phase 4 (Week 3): Adaptive context loading with file re-reading from source.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class AdaptiveContextLoader:
    """
    Adaptively load context based on file size and relevance score.
    
    For small, highly-relevant files, loads the entire file to provide
    LLM with complete context. For large or low-relevance files, uses
    only the retrieved chunks.
    
    CRITICAL: Re-reads files from disk/Git instead of concatenating chunks
    to preserve imports, class definitions, and global context.
    """
    
    def __init__(
        self,
        repo_base_path: str = "/tmp/repos",
        file_size_threshold: int = 500,
        score_threshold: float = 0.8,
    ):
        """
        Initialize the adaptive context loader.
        
        Args:
            repo_base_path: Base path where repositories are cloned/stored locally.
            file_size_threshold: Max file size (in lines) for full file loading.
            score_threshold: Min relevance score to trigger full file loading.
        """
        self.repo_base_path = Path(repo_base_path)
        self.file_size_threshold = file_size_threshold
        self.score_threshold = score_threshold
    
    async def load_context(
        self,
        search_results: List[Dict[str, Any]],
        query: str,
    ) -> List[Dict[str, Any]]:
        """
        Decide whether to load full file or just chunks.
        
        Logic:
        - If top result score > score_threshold AND file < file_size_threshold lines: load full file
        - Else: return chunks as-is
        
        Args:
            search_results: List of search result dictionaries from vector store.
            query: Original user query (for logging/context).
        
        Returns:
            Enhanced results with full file content where applicable.
        """
        logger.info(f"🔍 Adaptive Context: Processing {len(search_results)} search results (threshold: score>{self.score_threshold}, size<{self.file_size_threshold} lines)")
        enhanced_results = []
        
        for result in search_results:
            payload = result.get("payload", {})
            file_path = payload.get("file_path", "")
            absolute_file_path = payload.get("absolute_file_path")  # NEW: Try absolute path first
            
            # Get relevance score (prefer rerank_score, fallback to score)
            score = result.get("rerank_score", result.get("score", 0.0))
            
            # Get file size from metadata (added in Phase 4)
            file_size = payload.get("file_line_count", 9999)
            
            # Decide whether to load full file
            if score > self.score_threshold and file_size < self.file_size_threshold:
                logger.info(
                    f"🔥 Adaptive context TRIGGERED: score={score:.3f} > {self.score_threshold}, "
                    f"file_size={file_size} < {self.file_size_threshold} lines. "
                    f"Loading full file: {file_path}"
                )
                
                try:
                    # Load full file from source (prefer absolute_file_path if available)
                    full_content = await self._load_full_file(
                        file_path=absolute_file_path or file_path,
                        repo_name=payload.get("repo_name"),
                        branch=payload.get("branch"),
                    )
                    
                    if full_content:
                        # Replace chunk content with full file
                        result["payload"]["content"] = full_content
                        result["payload"]["context_mode"] = "full_file"
                        logger.info(
                            f"✅ Loaded full file: {file_path} ({file_size} lines)"
                        )
                    else:
                        # Fallback to chunk if file loading failed
                        result["payload"]["context_mode"] = "chunk"
                        logger.warning(
                            f"⚠️ Failed to load full file: {file_path}. Using chunk."
                        )
                
                except Exception as e:
                    logger.warning(
                        f"⚠️ Error loading full file {file_path}: {e}. Using chunk."
                    )
                    result["payload"]["context_mode"] = "chunk"
            else:
                # Use chunk as-is
                result["payload"]["context_mode"] = "chunk"
                logger.info(
                    f"❌ Adaptive context SKIPPED: {file_path} "
                    f"(score={score:.3f} {'<=' if score <= self.score_threshold else '>'} {self.score_threshold}, "
                    f"size={file_size} {'>=' if file_size >= self.file_size_threshold else '<'} {self.file_size_threshold})"
                )
            
            enhanced_results.append(result)
        
        return enhanced_results
    
    async def _load_full_file(
        self,
        file_path: str,
        repo_name: Optional[str] = None,
        branch: Optional[str] = None,
    ) -> Optional[str]:
        """
        Load full file content from SOURCE (NOT concatenating chunks).
        
        CRITICAL FIX: Do NOT concatenate chunks - this loses imports and class structure.
        Instead, re-read the original file from local disk.
        
        ENHANCED Path Resolution Strategy (Issue 3.2 Fix):
        1. Try absolute path first (if file_path is already absolute)
        2. Try relative to current working directory
        3. Try multiple repo naming patterns in repo_base_path
        4. Try searching /tmp/repos with pattern matching
        5. Fallback: Return None (caller will use chunk)
        
        Args:
            file_path: Path to the file (relative to repo root OR absolute).
            repo_name: Repository name (e.g., "owner/repo" or "repo").
            branch: Branch name.
        
        Returns:
            Full file content as string, or None if not found.
        """
        # STEP 1: Try reading from absolute path FIRST (if file_path is absolute)
        file_path_obj = Path(file_path)
        if file_path_obj.is_absolute():
            # Try direct path first
            if file_path_obj.exists() and file_path_obj.is_file():
                try:
                    content = file_path_obj.read_text(encoding='utf-8')
                    logger.info(f"✅ Successfully read file from absolute path: {file_path}")
                    return content
                except Exception as e:
                    logger.warning(f"Failed to read from absolute path {file_path}: {e}")
            
            # DOCKER FIX: Try remapping host path to container path
            # /Users/huangan/VNPTSpace/new/ → /mnt/repos/
            if str(file_path_obj).startswith("/Users/huangan/VNPTSpace/new/"):
                container_path = Path("/mnt/repos") / file_path_obj.relative_to("/Users/huangan/VNPTSpace/new")
                if container_path.exists() and container_path.is_file():
                    try:
                        content = container_path.read_text(encoding='utf-8')
                        logger.info(f"✅ Successfully read file from container mount: {container_path}")
                        return content
                    except Exception as e:
                        logger.warning(f"Failed to read from container mount {container_path}: {e}")
        
        # STEP 2: Try reading relative to current working directory
        # (useful when code is in the local project directory)
        cwd_path = Path.cwd() / file_path
        if cwd_path.exists() and cwd_path.is_file():
            try:
                content = cwd_path.read_text(encoding='utf-8')
                logger.debug(f"✅ Successfully read file from cwd: {cwd_path}")
                return content
            except Exception as e:
                logger.warning(f"Failed to read from cwd {cwd_path}: {e}")
        
        # STEP 3: Try multiple repo naming patterns in repo_base_path
        if repo_name and branch:
            # Sanitize repo_name (remove owner prefix if present, normalize separators)
            repo_name_clean = repo_name.split('/')[-1] if '/' in repo_name else repo_name
            repo_name_sanitized = repo_name.replace('/', '_').replace('\\', '_')
            
            # Try multiple possible local paths with various naming patterns
            possible_paths = [
                # Pattern 1: repo_branch format
                self.repo_base_path / f"{repo_name_clean}_{branch}" / file_path,
                self.repo_base_path / f"{repo_name_sanitized}_{branch}" / file_path,
                
                # Pattern 2: Just repo name (no branch suffix)
                self.repo_base_path / repo_name_clean / file_path,
                self.repo_base_path / repo_name_sanitized / file_path,
                
                # Pattern 3: Full repo path with owner
                self.repo_base_path / repo_name / file_path,
                
                # Pattern 4: Hash-based directory (if repo name was hashed)
                self.repo_base_path / f"{abs(hash(repo_name))}" / file_path,
            ]
            
            for local_path in possible_paths:
                if local_path.exists() and local_path.is_file():
                    try:
                        content = local_path.read_text(encoding='utf-8')
                        logger.debug(f"✅ Successfully read file from: {local_path}")
                        return content
                    except Exception as e:
                        logger.warning(f"Failed to read from {local_path}: {e}")
                        continue
        
        # STEP 4: Last resort - search /tmp/repos with glob pattern matching
        # (handles cases where directory name doesn't match expected patterns)
        if repo_name and self.repo_base_path.exists():
            repo_name_pattern = repo_name.split('/')[-1]  # Get repo name without owner
            try:
                # Find all directories in repo_base_path that might contain the repo
                for repo_dir in self.repo_base_path.iterdir():
                    if repo_dir.is_dir() and repo_name_pattern.lower() in repo_dir.name.lower():
                        candidate_file = repo_dir / file_path
                        if candidate_file.exists() and candidate_file.is_file():
                            try:
                                content = candidate_file.read_text(encoding='utf-8')
                                logger.debug(f"✅ Successfully read file from glob search: {candidate_file}")
                                return content
                            except Exception as e:
                                logger.warning(f"Failed to read from {candidate_file}: {e}")
            except Exception as e:
                logger.warning(f"Glob search failed: {e}")
        
        # File not found on disk after all attempts
        logger.warning(
            f"⚠️ File not found on disk after exhaustive search: {file_path} "
            f"(repo={repo_name}, branch={branch}). "
            f"Checked repo_base_path={self.repo_base_path}, cwd={Path.cwd()}. "
            f"Using chunk content as fallback."
        )
        return None
