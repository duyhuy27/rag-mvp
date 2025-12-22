"""
Update Analyzer Module (Phase 3.5.1).

Analyzes updates between local and remote commits, building
reverse mappings from files to their MR contexts.

Core Algorithm: Reverse Mapping
1. Get commit range (local..remote)
2. For each commit: Map to MR (via GitLab API)
3. For each commit: Get changed files (via git show)
4. Aggregate: Build file_context_map {file_path: [list of MR contexts]}

Features:
- Async parallel fetching with Semaphore (anti-DDOS)
- MR caching to avoid duplicate API calls
- Shared file detection for UI highlighting
"""

import asyncio
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from scripts.lib.gitlab_client import GitLabClient

logger = logging.getLogger(__name__)


# ==================================
# Data Classes
# ==================================


@dataclass
class CommitInfo:
    """Information about a single commit."""
    
    sha: str
    message: str
    author: str
    files: List[str] = field(default_factory=list)


@dataclass
class MRContext:
    """Merge Request context information."""
    
    iid: int
    title: str
    author: str
    web_url: str
    commits: List[str] = field(default_factory=list)
    files: Set[str] = field(default_factory=set)
    
    @property
    def context_string(self) -> str:
        """Format as context string for metadata."""
        return f"MR!{self.iid}: {self.title}"


@dataclass
class UpdateAnalysisResult:
    """
    Result of update analysis.
    
    Contains both MR-centric and File-centric views for
    different use cases (UI rendering vs ingestion).
    """
    
    # MR-centric view (for Tree UI)
    mr_map: Dict[int, MRContext] = field(default_factory=dict)
    
    # File-centric view (for ingestion)
    file_context_map: Dict[str, List[str]] = field(default_factory=dict)
    
    # Orphan commits (direct push, not in any MR)
    orphan_commits: List[CommitInfo] = field(default_factory=list)
    
    # Stats
    total_commits: int = 0
    total_files: int = 0
    
    # Files modified by multiple MRs (for UI highlighting)
    shared_files: Set[str] = field(default_factory=set)
    
    def is_empty(self) -> bool:
        """Check if analysis found any changes."""
        return self.total_commits == 0


# ==================================
# Update Analyzer Engine
# ==================================


class UpdateAnalyzer:
    """
    Analyzes updates between local and remote commits.
    
    Builds reverse mappings from files to their MR contexts,
    enabling per-file metadata injection during ingestion.
    
    Usage:
        async with UpdateAnalyzer() as analyzer:
            result = await analyzer.analyze_updates(
                repo_path="/path/to/repo",
                repo_url="https://gitlab.com/group/project",
                local_commit="abc123",
                remote_commit="def456",
            )
            
            # Use result.file_context_map for ingestion
            # Use result.mr_map for UI rendering
    """
    
    # Anti-DDOS: Max concurrent GitLab API requests
    MAX_CONCURRENT_REQUESTS = 10
    
    def __init__(self):
        """Initialize the analyzer."""
        self.gitlab_client: Optional[GitLabClient] = None
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._mr_cache: Dict[str, Optional[MRContext]] = {}  # commit_sha -> MR
    
    async def __aenter__(self):
        """Async context manager entry."""
        self.gitlab_client = GitLabClient()
        self._semaphore = asyncio.Semaphore(self.MAX_CONCURRENT_REQUESTS)
        self._mr_cache = {}
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        self._mr_cache.clear()
    
    async def analyze_updates(
        self,
        repo_path: Path,
        repo_url: str,
        local_commit: str,
        remote_commit: str,
    ) -> UpdateAnalysisResult:
        """
        Main entry point: Analyze updates between commits.
        
        Args:
            repo_path: Path to cloned repository (with .git).
            repo_url: GitLab repository URL.
            local_commit: Last ingested commit hash.
            remote_commit: Current remote commit hash.
            
        Returns:
            UpdateAnalysisResult with mr_map, file_context_map, etc.
        """
        result = UpdateAnalysisResult()
        
        try:
            # Step 1: Get commit range
            commits = self._get_commit_range(repo_path, local_commit, remote_commit)
            
            if not commits:
                logger.info("No commits found in range %s..%s", local_commit[:8], remote_commit[:8])
                return result
            
            result.total_commits = len(commits)
            logger.info("Found %d commits to analyze", len(commits))
            
            # Step 2: Get changed files for each commit (local git operation)
            for commit in commits:
                commit.files = self._get_commit_files(repo_path, commit.sha)
            
            # Step 3: Parallel fetch MR info for all commits
            commit_mr_map = await self._fetch_mr_for_commits(repo_url, commits)
            
            # Step 4: Build aggregated structures
            file_to_mrs: Dict[str, Set[int]] = {}  # file -> set of MR iids
            
            for commit in commits:
                mr = commit_mr_map.get(commit.sha)
                
                if mr:
                    # Add to MR map
                    if mr.iid not in result.mr_map:
                        result.mr_map[mr.iid] = mr
                    
                    # Track commit and files under this MR
                    result.mr_map[mr.iid].commits.append(commit.sha)
                    result.mr_map[mr.iid].files.update(commit.files)
                    
                    # Build file -> MRs mapping
                    for file_path in commit.files:
                        if file_path not in file_to_mrs:
                            file_to_mrs[file_path] = set()
                        file_to_mrs[file_path].add(mr.iid)
                else:
                    # Orphan commit (direct push)
                    result.orphan_commits.append(commit)
                    
                    # Still track files for context
                    for file_path in commit.files:
                        if file_path not in file_to_mrs:
                            file_to_mrs[file_path] = set()
                        # Use 0 as placeholder for "direct push"
            
            # Step 5: Build file_context_map
            all_files: Set[str] = set()
            
            for file_path, mr_iids in file_to_mrs.items():
                all_files.add(file_path)
                
                # Build context list for this file
                contexts = []
                for mr_iid in sorted(mr_iids):
                    if mr_iid in result.mr_map:
                        contexts.append(result.mr_map[mr_iid].context_string)
                
                # Add orphan context if file was touched by direct push
                orphan_files = set()
                for orphan in result.orphan_commits:
                    orphan_files.update(orphan.files)
                
                if file_path in orphan_files and not contexts:
                    # Only direct push, no MR
                    contexts.append("Direct Push")
                
                if contexts:
                    result.file_context_map[file_path] = contexts
                
                # Detect shared files (modified by multiple MRs)
                if len(mr_iids) > 1:
                    result.shared_files.add(file_path)
            
            result.total_files = len(all_files)
            
            logger.info(
                "Analysis complete: %d MRs, %d files, %d shared files",
                len(result.mr_map),
                result.total_files,
                len(result.shared_files),
            )
            
            return result
            
        except Exception as e:
            logger.error("Update analysis failed: %s", str(e))
            raise
    
    # ==================================
    # Git Operations (Local)
    # ==================================
    
    def _get_commit_range(
        self,
        repo_path: Path,
        from_commit: str,
        to_commit: str,
    ) -> List[CommitInfo]:
        """
        Get list of commits between from_commit and to_commit.
        
        Uses: git log from_commit..to_commit --format="%H|%s|%an"
        """
        try:
            result = subprocess.run(
                [
                    "git", "log",
                    f"{from_commit}..{to_commit}",
                    "--format=%H|%s|%an",
                    "--reverse",  # Oldest first
                ],
                cwd=repo_path,
                capture_output=True,
                text=True,
                check=True,
            )
            
            commits = []
            for line in result.stdout.strip().split("\n"):
                if not line.strip():
                    continue
                
                parts = line.split("|", 2)
                if len(parts) >= 3:
                    commits.append(CommitInfo(
                        sha=parts[0],
                        message=parts[1],
                        author=parts[2],
                    ))
            
            return commits
            
        except subprocess.CalledProcessError as e:
            logger.error("Failed to get commit range: %s", e.stderr)
            return []
    
    def _get_commit_files(
        self,
        repo_path: Path,
        commit_sha: str,
    ) -> List[str]:
        """
        Get list of files changed in a specific commit.
        
        Uses: git show --name-only --format="" <sha>
        """
        try:
            result = subprocess.run(
                [
                    "git", "show",
                    "--name-only",
                    "--format=",  # No commit info, just files
                    commit_sha,
                ],
                cwd=repo_path,
                capture_output=True,
                text=True,
                check=True,
            )
            
            files = [
                f.strip()
                for f in result.stdout.strip().split("\n")
                if f.strip()
            ]
            
            return files
            
        except subprocess.CalledProcessError as e:
            logger.warning("Failed to get files for commit %s: %s", commit_sha[:8], e.stderr)
            return []
    
    # ==================================
    # GitLab API Operations (Async)
    # ==================================
    
    async def _fetch_mr_for_commits(
        self,
        repo_url: str,
        commits: List[CommitInfo],
    ) -> Dict[str, Optional[MRContext]]:
        """
        Parallel fetch MR info for all commits.
        
        Uses Semaphore to limit concurrent requests (anti-DDOS).
        Uses cache to avoid duplicate API calls for same MR.
        """
        async def fetch_single(commit: CommitInfo) -> tuple:
            """Fetch MR for a single commit with rate limiting."""
            # Check cache first
            if commit.sha in self._mr_cache:
                return commit.sha, self._mr_cache[commit.sha]
            
            async with self._semaphore:
                try:
                    mr_info = await self.gitlab_client.get_mr_for_commit(
                        repo_url=repo_url,
                        commit_sha=commit.sha,
                    )
                    
                    if mr_info:
                        mr_context = MRContext(
                            iid=mr_info.get("iid", 0),
                            title=mr_info.get("title", "Unknown"),
                            author=mr_info.get("author", {}).get("username", "unknown"),
                            web_url=mr_info.get("web_url", ""),
                        )
                        self._mr_cache[commit.sha] = mr_context
                        return commit.sha, mr_context
                    else:
                        self._mr_cache[commit.sha] = None
                        return commit.sha, None
                        
                except Exception as e:
                    logger.warning(
                        "Failed to fetch MR for commit %s: %s",
                        commit.sha[:8],
                        str(e),
                    )
                    return commit.sha, None
        
        # Parallel fetch with asyncio.gather
        logger.info("Fetching MR info for %d commits (max %d concurrent)...", 
                    len(commits), self.MAX_CONCURRENT_REQUESTS)
        
        results = await asyncio.gather(
            *[fetch_single(c) for c in commits],
            return_exceptions=True,
        )
        
        # Build result dict
        commit_mr_map = {}
        for result in results:
            if isinstance(result, Exception):
                logger.warning("Fetch exception: %s", result)
                continue
            commit_sha, mr = result
            commit_mr_map[commit_sha] = mr
        
        # Log cache stats
        cached_count = sum(1 for v in self._mr_cache.values() if v is not None)
        logger.info("MR cache: %d commits mapped to %d unique MRs", 
                    len(self._mr_cache), cached_count)
        
        return commit_mr_map
