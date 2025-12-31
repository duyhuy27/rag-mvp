"""
State Manager Module.

Singleton service for managing ingestion state across multiple repositories.
Provides thread-safe operations for tracking last processed commit hashes.

Key Features:
- Thread-safe file locking for concurrent access
- Atomic write operations (temp file + rename)
- Automatic state file initialization
- Pydantic validation for data integrity
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from filelock import FileLock

from app.schemas.state import IngestionStateFile, RepoState

logger = logging.getLogger(__name__)

# State file location (persistent across container restarts)
STATE_FILE_PATH = Path("data/ingestion_state.json")
LOCK_FILE_PATH = Path("data/ingestion_state.json.lock")


class StateManager:
    """
    Singleton manager for repository ingestion state.
    
    Manages persistent state tracking for incremental ingestion.
    Uses file locking to ensure thread-safe concurrent access.
    
    Usage:
        state_manager = StateManager()
        state = state_manager.get_state(repo_key)
        state_manager.update_state(repo_key, commit_hash, metadata)
    """
    
    _instance: Optional["StateManager"] = None
    
    def __new__(cls):
        """Singleton pattern: ensure only one instance exists."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        """Initialize state manager (only once due to singleton)."""
        if self._initialized:
            return
        
        self.state_file = STATE_FILE_PATH
        self.lock_file = LOCK_FILE_PATH
        self.file_lock = FileLock(str(self.lock_file), timeout=10)
        
        # Ensure parent directory exists
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize empty state file if not exists
        self._ensure_state_file_exists()
        
        self._initialized = True
        logger.info("StateManager initialized: %s", self.state_file)
    
    def _ensure_state_file_exists(self):
        """Create empty state file if it doesn't exist."""
        if not self.state_file.exists():
            empty_state = IngestionStateFile(version="1.0", repos={})
            self._write_state_file(empty_state)
            logger.info("Created new state file: %s", self.state_file)
    
    def _read_state_file(self) -> IngestionStateFile:
        """
        Read and validate state file.
        
        Returns:
            Validated IngestionStateFile instance.
        
        Raises:
            ValueError: If state file is corrupted or invalid.
        """
        with self.file_lock:
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                # Validate with Pydantic
                state = IngestionStateFile(**data)
                return state
            
            except json.JSONDecodeError as e:
                logger.error("State file corrupted (invalid JSON): %s", str(e))
                raise ValueError(f"Corrupted state file: {self.state_file}") from e
            
            except Exception as e:
                logger.error("Failed to read state file: %s", str(e))
                raise
    
    def _write_state_file(self, state: IngestionStateFile):
        """
        Write state to file atomically.
        
        Uses temp file + rename pattern to ensure atomic writes.
        This prevents partial writes during crashes.
        
        Args:
            state: The state object to persist.
        """
        with self.file_lock:
            temp_file = self.state_file.with_suffix(".tmp")
            
            try:
                # Write to temp file
                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(
                        state.model_dump(mode="json"),
                        f,
                        indent=2,
                        ensure_ascii=False,
                    )
                
                # Atomic rename (POSIX guarantees atomicity)
                temp_file.replace(self.state_file)
                
                logger.debug("State file written atomically")
            
            except Exception as e:
                # Clean up temp file on failure
                if temp_file.exists():
                    temp_file.unlink()
                logger.error("Failed to write state file: %s", str(e))
                raise
    
    @staticmethod
    def _make_repo_key(repo_url: str, branch: str) -> str:
        """
        Generate unique sanitized key for a repository.
        
        Phase 3.6 Update: Use MD5 hash to sanitize URL special characters.
        Raw URL contains `:`, `/`, `@` which can cause issues with filesystem/JSON keys.
        
        Format: {md5_hash}_{branch}
        
        Args:
            repo_url: Repository URL.
            branch: Branch name.
            
        Returns:
            Unique repo key string (e.g., "a1b2c3d4e5f6..._{branch}").
        
        Examples:
            >>> _make_repo_key("https://gitlab.com/user/repo.git", "main")
            "5d41402abc4b2a76b9719d911017c592_main"
        """
        import hashlib
        
        # Sanitize URL with MD5 hash (collision-resistant, fixed-length)
        url_hash = hashlib.md5(repo_url.encode()).hexdigest()
        return f"{url_hash}_{branch}"
    
    def get_state(self, repo_url: str, branch: str) -> Optional[RepoState]:
        """
        Get state for a specific repository.
        
        Args:
            repo_url: Repository URL.
            branch: Branch name.
            
        Returns:
            RepoState if exists, None otherwise.
        """
        repo_key = self._make_repo_key(repo_url, branch)
        
        try:
            state_file = self._read_state_file()
            repo_state = state_file.repos.get(repo_key)
            
            if repo_state:
                logger.debug(
                    "Found state for %s: commit=%s",
                    repo_key,
                    repo_state.last_commit_hash[:8],
                )
            else:
                logger.debug("No state found for %s", repo_key)
            
            return repo_state
        
        except Exception as e:
            logger.error("Error reading state for %s: %s", repo_key, str(e))
            return None
    
    def update_state(
        self,
        repo_url: str,
        branch: str,
        commit_hash: str,
        total_chunks: int = 0,
        ingestion_mode: str = "full",
    ):
        """
        Update state for a repository after successful ingestion.
        
        Args:
            repo_url: Repository URL.
            branch: Branch name.
            commit_hash: Latest commit hash processed.
            total_chunks: Total chunks indexed.
            ingestion_mode: Mode used (full/incremental/skipped).
        """
        repo_key = self._make_repo_key(repo_url, branch)
        
        try:
            state_file = self._read_state_file()
            
            # Create or update repo state
            new_state = RepoState(
                last_commit_hash=commit_hash,
                last_updated_at=datetime.utcnow(),
                repo_url=repo_url,
                branch=branch,
                total_chunks=total_chunks,
                ingestion_mode=ingestion_mode,
            )
            
            state_file.repos[repo_key] = new_state
            
            # Write back atomically
            self._write_state_file(state_file)
            
            logger.info(
                "Updated state for %s: commit=%s, chunks=%d, mode=%s",
                repo_key,
                commit_hash[:8],
                total_chunks,
                ingestion_mode,
            )
        
        except Exception as e:
            logger.error("Failed to update state for %s: %s", repo_key, str(e))
            raise
    
    def delete_state(self, repo_url: str, branch: str):
        """
        Delete state for a repository.
        
        Used for cleanup or forced re-ingestion.
        
        Args:
            repo_url: Repository URL.
            branch: Branch name.
        """
        repo_key = self._make_repo_key(repo_url, branch)
        
        try:
            state_file = self._read_state_file()
            
            if repo_key in state_file.repos:
                del state_file.repos[repo_key]
                self._write_state_file(state_file)
                logger.info("Deleted state for %s", repo_key)
            else:
                logger.warning("No state to delete for %s", repo_key)
        
        except Exception as e:
            logger.error("Failed to delete state for %s: %s", repo_key, str(e))
            raise
    
    def get_all_states(self) -> Dict[str, RepoState]:
        """
        Get all repository states.
        
        Used by CLI dashboard for health checks.
        
        Returns:
            Dictionary mapping repo_key to RepoState.
        """
        try:
            state_file = self._read_state_file()
            logger.debug("Retrieved %d repo states", len(state_file.repos))
            return state_file.repos
        
        except Exception as e:
            logger.error("Failed to get all states: %s", str(e))
            return {}
