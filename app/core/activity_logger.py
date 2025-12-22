"""
Activity Logger Module.

Singleton service for logging all ingestion activities to audit trail.
Provides thread-safe JSON Lines (JSONL) logging for traceability.

Key Features:
- Thread-safe file locking for concurrent access
- Automatic log rotation when file exceeds 10MB
- Pydantic validation for data integrity
- Singleton pattern for global access
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from filelock import FileLock

from app.schemas.activity_log import ActivityAction, ActivityLog, ActivityStatus

logger = logging.getLogger(__name__)

# Log file location (persistent across container restarts)
ACTIVITY_LOG_PATH = Path("data/activity_log.jsonl")
LOCK_FILE_PATH = Path("data/activity_log.jsonl.lock")

# Max log file size before rotation (10MB)
MAX_LOG_SIZE = 10 * 1024 * 1024


class ActivityLogger:
    """
    Singleton logger for activity audit trail.
    
    Logs all ingestion activities to JSONL format for easy parsing
    and long-term audit trail tracking.
    
    Usage:
        logger = ActivityLogger()
        logger.log(
            action=ActivityAction.INGEST_FULL,
            repo_name="memoria-rag-backend",
            branch="develop",
            status=ActivityStatus.SUCCESS,
            details="Added 832 chunks",
            duration_ms=25400,
        )
    """
    
    _instance: Optional["ActivityLogger"] = None
    
    def __new__(cls):
        """Singleton pattern: ensure only one instance exists."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        """Initialize activity logger (only once due to singleton)."""
        if self._initialized:
            return
        
        self.log_file = ACTIVITY_LOG_PATH
        self.lock_file = LOCK_FILE_PATH
        self.file_lock = FileLock(str(self.lock_file), timeout=10)
        
        # Ensure parent directory exists
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Create empty log file if not exists
        if not self.log_file.exists():
            self.log_file.touch()
            logger.info("Created new activity log file: %s", self.log_file)
        
        self._initialized = True
        logger.info("ActivityLogger initialized: %s", self.log_file)
    
    def _check_rotation(self):
        """
        Check if log file needs rotation.
        
        If file exceeds MAX_LOG_SIZE, rename it with timestamp
        and create a new empty log file.
        """
        if not self.log_file.exists():
            return
        
        file_size = self.log_file.stat().st_size
        
        if file_size > MAX_LOG_SIZE:
            # Rotate: rename to activity_log.{timestamp}.jsonl
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            rotated_name = self.log_file.with_stem(f"activity_log.{timestamp}")
            
            self.log_file.rename(rotated_name)
            self.log_file.touch()
            
            logger.info(
                "Rotated activity log: %s -> %s (size: %d bytes)",
                self.log_file.name,
                rotated_name.name,
                file_size,
            )
    
    def log(
        self,
        action: ActivityAction,
        repo_name: str,
        branch: str,
        status: ActivityStatus,
        details: str = "",
        duration_ms: int = 0,
    ):
        """
        Log an activity to the audit trail.
        
        Thread-safe append operation with file locking.
        Automatically validates data via Pydantic before writing.
        
        Args:
            action: Type of action performed.
            repo_name: Repository name.
            branch: Branch name.
            status: Outcome of the action.
            details: Additional details (optional).
            duration_ms: Duration in milliseconds (optional).
        
        Raises:
            ValueError: If log entry fails validation.
        """
        # Create and validate log entry
        log_entry = ActivityLog(
            timestamp=datetime.utcnow(),
            action=action,
            repo_name=repo_name,
            branch=branch,
            status=status,
            details=details,
            duration_ms=duration_ms,
        )
        
        # Thread-safe file write
        with self.file_lock:
            try:
                # Check if rotation needed
                self._check_rotation()
                
                # Append to JSONL file
                with open(self.log_file, "a", encoding="utf-8") as f:
                    json_line = log_entry.model_dump_json() + "\n"
                    f.write(json_line)
                
                logger.debug(
                    "Logged activity: %s %s/%s -> %s (%dms)",
                    action.value,
                    repo_name,
                    branch,
                    status.value,
                    duration_ms,
                )
            
            except Exception as e:
                logger.error("Failed to write activity log: %s", str(e))
                raise
    
    def get_recent_logs(self, count: int = 5) -> list[ActivityLog]:
        """
        Get the most recent log entries.
        
        Reads from the end of the file backwards to get last N entries.
        Used by CLI dashboard to show recent activity.
        
        Args:
            count: Number of recent logs to retrieve.
        
        Returns:
            List of ActivityLog entries (newest first).
        """
        with self.file_lock:
            try:
                if not self.log_file.exists():
                    return []
                
                # Read all lines and take last N
                with open(self.log_file, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                
                # Parse last N lines as JSON
                recent_lines = lines[-count:] if len(lines) >= count else lines
                
                logs = []
                for line in reversed(recent_lines):
                    try:
                        data = json.loads(line.strip())
                        log = ActivityLog(**data)
                        logs.append(log)
                    except (json.JSONDecodeError, ValueError) as e:
                        logger.warning("Skipping invalid log line: %s", str(e))
                        continue
                
                return logs
            
            except Exception as e:
                logger.error("Failed to read recent logs: %s", str(e))
                return []
