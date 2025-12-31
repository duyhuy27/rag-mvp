"""
Local Git Analyzer Module.

Analyzes local git repository history to extract rich metadata (ticket IDs,
commit messages) without external API calls. Implements "Local-First Intelligence"
strategy for Phase 3.5+.

CRITICAL GUARDRAILS (Tech Lead Review):
1. Loop per commit + `git show --name-only` (NO diff range)
2. Use `rich.progress.track` for UX
3. Format: "Context: [TICKET] msg; [TICKET2] msg2"
4. Decode with `errors='replace'`
"""

import logging
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set

from rich.progress import track

logger = logging.getLogger(__name__)


# Regex pattern for extracting ticket IDs from commit messages
# Matches: [M2M-123], M2M-123, [PROJ-99], PROJ-99, [TEST-1], etc.
# Pattern: optional bracket, 1+ uppercase/digits, hyphen, 1+ digits, optional bracket
TICKET_PATTERN = re.compile(r"\[?([A-Z0-9]+-\d+)\]?")


@dataclass
class FileContext:
    """
    Aggregated context for a single file from git history.
    
    Attributes:
        ticket_ids: Unique set of ticket IDs that touched this file.
        commit_messages: All commit messages that modified this file.
        commit_hashes: All commit hashes that modified this file.
        last_commit_hash: Most recent commit hash.
    """
    
    ticket_ids: Set[str]
    commit_messages: List[str]
    commit_hashes: List[str]
    last_commit_hash: str
    
    def to_intent_summary(self) -> str:
        """
        Format intent_summary string for semantic search.
        
        Format: "Context: [TICKET-ID] message; [TICKET-ID2] message2"
        
        Returns:
            Formatted context string.
        """
        if not self.ticket_ids and not self.commit_messages:
            return ""
        
        parts = []
        
        # Group messages by ticket ID
        for ticket_id in sorted(self.ticket_ids):
            related_messages = [
                msg for msg in self.commit_messages
                if ticket_id in msg
            ]
            
            if related_messages:
                # Use first message for each ticket
                parts.append(f"[{ticket_id}] {related_messages[0]}")
        
        # Add uncategorized messages
        uncategorized = [
            msg for msg in self.commit_messages
            if not any(tid in msg for tid in self.ticket_ids)
        ]
        
        if uncategorized:
            parts.extend(uncategorized)
        
        # Join with semicolon separator (Guardrail 3)
        return "Context: " + "; ".join(parts) if parts else ""


class LocalGitAnalyzer:
    """
    Analyze local git repository to extract metadata without API calls.
    
    This class implements the "Local-First Intelligence" strategy by running
    git commands (subprocess) on a cloned repository to extract ticket IDs
    and commit messages.
    
    Usage:
        analyzer = LocalGitAnalyzer(repo_path)
        file_context_map = analyzer.analyze_changes(since_hash, current_hash)
    """
    
    def __init__(self, repo_path: Path):
        """
        Initialize analyzer with repository path.
        
        Args:
            repo_path: Path to cloned git repository (must contain .git folder).
        """
        self.repo_path = Path(repo_path)
        
        if not (self.repo_path / ".git").exists():
            raise ValueError(
                f"Not a git repository: {repo_path} (missing .git folder)"
            )
        
        logger.info("Initialized LocalGitAnalyzer for: %s", self.repo_path)
    
    def _run_git_command(
        self,
        args: List[str],
        check: bool = True,
    ) -> str:
        """
        Run git command with error handling (Guardrail 4).
        
        Args:
            args: Git command arguments (e.g., ["log", "--oneline"]).
            check: Whether to raise on non-zero exit code.
            
        Returns:
            Command output as decoded string.
            
        Raises:
            subprocess.CalledProcessError: If command fails and check=True.
        """
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=self.repo_path,
                capture_output=True,
                check=check,
            )
            
            # GUARDRAIL 4: Decode with errors='replace' to handle unusual characters
            output = result.stdout.decode("utf-8", errors="replace")
            return output.strip()
        
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr.decode("utf-8", errors="replace")
            logger.error("Git command failed: %s", error_msg)
            raise
    
    def extract_ticket_ids(self, message: str) -> Set[str]:
        """
        Extract ticket IDs from commit message using regex.
        
        Args:
            message: Commit message string.
            
        Returns:
            Set of unique ticket IDs (e.g., {"M2M-123", "PROJ-99"}).
        """
        matches = TICKET_PATTERN.findall(message)
        return set(matches)
    
    def get_files_changed_by_commit(self, commit_hash: str) -> List[str]:
        """
        Get list of files changed by a specific commit (Guardrail 1).
        
        CRITICAL: This uses `git show --name-only` per commit, NOT diff range.
        
        Args:
            commit_hash: Commit SHA to analyze.
            
        Returns:
            List of changed file paths (relative to repo root).
        """
        # GUARDRAIL 1: Use `git show --name-only --format=""` per commit
        output = self._run_git_command([
            "show",
            "--name-only",
            "--format=",
            commit_hash,
        ])
        
        if not output:
            return []
        
        # Filter out empty lines
        files = [line.strip() for line in output.split("\n") if line.strip()]
        return files
    
    def get_commits_in_range(
        self,
        since_hash: str | None,
        current_hash: str,
    ) -> List[Dict[str, str]]:
        """
        Get list of commits between two hashes, or full history if since_hash is None.
        
        Args:
            since_hash: Starting commit (exclusive). If None, returns full history up to current_hash.
            current_hash: Ending commit (inclusive).
            
        Returns:
            List of dicts with keys: hash, message.
        """
        # CRITICAL: Conditional git log command based on since_hash
        if since_hash:
            # Case 1 (Incremental): Use 2-dot range for linear history (git log A..B)
            git_range = f"{since_hash}..{current_hash}"
            logger.info("Incremental scan: %s..%s", since_hash[:8], current_hash[:8])
        else:
            # Case 2 (First Run / Full Scan): Traverse from current_hash to root
            git_range = current_hash
            logger.info("Full history scan: traversing from %s to root", current_hash[:8])
        
        output = self._run_git_command([
            "log",
            "--format=%H|%s",
            git_range,
        ])
        
        if not output:
            logger.info("No commits found for range: %s", git_range)
            return []
        
        commits = []
        for line in output.split("\n"):
            if not line.strip():
                continue
            
            parts = line.split("|", 1)
            if len(parts) == 2:
                commits.append({
                    "hash": parts[0],
                    "message": parts[1],
                })
        
        logger.info("Found %d commits", len(commits))
        return commits
    
    def analyze_changes(
        self,
        since_hash: str | None,
        current_hash: str,
    ) -> Dict[str, FileContext]:
        """
        Analyze git history and map files to their context.
        
        This is the main entry point. It:
        1. Extracts commits in range (or full history if since_hash is None)
        2. For each commit (Guardrail 2: with progress bar):
           - Extract ticket IDs from message
           - Get files changed by that commit (Guardrail 1)
           - Map file -> tickets/messages
        3. Return aggregated context per file
        
        Args:
            since_hash: Starting commit (exclusive). If None, analyzes full history.
            current_hash: Ending commit (inclusive).
            
        Returns:
            Dict mapping file_path -> FileContext.
        """
        if since_hash:
            logger.info(
                "Analyzing changes from %s to %s",
                since_hash[:12],
                current_hash[:12],
            )
        else:
            logger.info(
                "Analyzing full history up to %s",
                current_hash[:12],
            )
        
        # Step 1: Get commits in range
        commits = self.get_commits_in_range(since_hash, current_hash)
        
        if not commits:
            logger.warning("No commits to analyze")
            return {}
        
        # Step 2: Build file context map
        file_map: Dict[str, FileContext] = {}
        
        # GUARDRAIL 2: Use rich.progress.track for UX
        for commit in track(
            commits,
            description="[cyan]Analyzing commits...",
            total=len(commits),
        ):
            commit_hash = commit["hash"]
            commit_message = commit["message"]
            
            # Extract ticket IDs
            ticket_ids = self.extract_ticket_ids(commit_message)
            
            # GUARDRAIL 1: Get files changed by THIS commit
            files_changed = self.get_files_changed_by_commit(commit_hash)
            
            logger.debug(
                "Commit %s: %d files changed, %d tickets found",
                commit_hash[:8],
                len(files_changed),
                len(ticket_ids),
            )
            
            # Update file context map
            for file_path in files_changed:
                if file_path not in file_map:
                    file_map[file_path] = FileContext(
                        ticket_ids=set(),
                        commit_messages=[],
                        commit_hashes=[],
                        last_commit_hash=commit_hash,
                    )
                
                # Aggregate ticket IDs
                file_map[file_path].ticket_ids.update(ticket_ids)
                
                # Aggregate commit messages (avoid duplicates)
                if commit_message not in file_map[file_path].commit_messages:
                    file_map[file_path].commit_messages.append(commit_message)
                
                # Track commit hashes
                file_map[file_path].commit_hashes.append(commit_hash)
                
                # Update last commit hash (latest in chronological order)
                file_map[file_path].last_commit_hash = commit_hash
        
        logger.info("Analysis complete: %d files mapped", len(file_map))
        return file_map
    
    def get_current_commit_hash(self) -> str:
        """
        Get current HEAD commit hash.
        
        Returns:
            Full 40-character commit SHA.
        """
        return self._run_git_command(["rev-parse", "HEAD"])
