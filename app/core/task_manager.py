"""
Task Manager Module.

Simple in-memory task tracking for background ingestion jobs.
Provides status updates and progress tracking for async operations.

Phase 3.8.1: MVP Task Tracking.
"""

import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional

# Configure module logger
logger = logging.getLogger(__name__)

# Cleanup threshold (seconds) - remove completed tasks older than 1 hour
TASK_CLEANUP_THRESHOLD = 3600


class TaskStatus(str, Enum):
    """Task execution status."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class TaskInfo:
    """Task information container."""
    task_id: str
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0
    total: int = 0
    message: str = ""
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    result: Optional[Dict] = None

    def to_dict(self) -> Dict:
        """Convert to dictionary for API response."""
        return {
            "task_id": self.task_id,
            "status": self.status.value,
            "progress": self.progress,
            "total": self.total,
            "percentage": round(self.progress / self.total * 100, 1) if self.total > 0 else 0,
            "message": self.message,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "result": self.result,
        }


class TaskManager:
    """
    In-memory task manager for tracking background jobs.
    
    Thread-safe operations for concurrent access from async tasks.
    Includes automatic cleanup of old completed tasks.
    """
    
    def __init__(self) -> None:
        self._tasks: Dict[str, TaskInfo] = {}
    
    def create_task(self, task_id: str, total: int = 0, message: str = "") -> TaskInfo:
        """
        Create a new task with the given ID.
        
        Also triggers cleanup of old completed tasks.
        
        Args:
            task_id: Unique task identifier.
            total: Total number of items to process.
            message: Initial status message.
        
        Returns:
            TaskInfo: The created task.
        """
        # Cleanup old tasks before creating new one
        self._cleanup_old_tasks()
        
        task = TaskInfo(
            task_id=task_id,
            status=TaskStatus.PENDING,
            total=total,
            message=message,
        )
        self._tasks[task_id] = task
        logger.debug("Created task: %s (total=%d)", task_id, total)
        return task
    
    def get_task(self, task_id: str) -> Optional[TaskInfo]:
        """
        Get task by ID.
        
        Args:
            task_id: Task identifier.
        
        Returns:
            TaskInfo if found, None otherwise.
        """
        return self._tasks.get(task_id)
    
    def update_progress(
        self,
        task_id: str,
        delta: int = 0,
        absolute: Optional[int] = None,
        message: Optional[str] = None,
    ) -> Optional[TaskInfo]:
        """
        Update task progress.
        
        Args:
            task_id: Task identifier.
            delta: Increment progress by this amount.
            absolute: Set progress to this absolute value.
            message: Optional new status message.
        
        Returns:
            Updated TaskInfo if found, None otherwise.
        """
        task = self._tasks.get(task_id)
        if not task:
            return None
        
        if absolute is not None:
            task.progress = absolute
        else:
            task.progress += delta
        
        if message:
            task.message = message
        
        task.updated_at = time.time()
        task.status = TaskStatus.PROCESSING
        
        return task
    
    def set_total(self, task_id: str, total: int) -> Optional[TaskInfo]:
        """
        Set the total count for a task.
        
        Args:
            task_id: Task identifier.
            total: Total number of items to process.
        
        Returns:
            Updated TaskInfo if found, None otherwise.
        """
        task = self._tasks.get(task_id)
        if task:
            task.total = total
            task.updated_at = time.time()
        return task
    
    def complete_task(
        self,
        task_id: str,
        message: str = "Completed",
        result: Optional[Dict] = None,
    ) -> Optional[TaskInfo]:
        """
        Mark a task as completed.
        
        Args:
            task_id: Task identifier.
            message: Completion message.
            result: Optional result data.
        
        Returns:
            Updated TaskInfo if found, None otherwise.
        """
        task = self._tasks.get(task_id)
        if not task:
            return None
        
        task.status = TaskStatus.COMPLETED
        task.message = message
        task.result = result
        task.updated_at = time.time()
        
        logger.info("Task completed: %s (%s)", task_id, message)
        return task
    
    def fail_task(
        self,
        task_id: str,
        error: str,
        message: str = "Failed",
    ) -> Optional[TaskInfo]:
        """
        Mark a task as failed.
        
        Args:
            task_id: Task identifier.
            error: Error message or exception string.
            message: Status message.
        
        Returns:
            Updated TaskInfo if found, None otherwise.
        """
        task = self._tasks.get(task_id)
        if not task:
            return None
        
        task.status = TaskStatus.FAILED
        task.message = message
        task.error = error
        task.updated_at = time.time()
        
        logger.error("Task failed: %s - %s", task_id, error)
        return task
    
    def _cleanup_old_tasks(self) -> int:
        """
        Remove completed/failed tasks older than threshold.
        
        Returns:
            Number of tasks removed.
        """
        now = time.time()
        to_remove = []
        
        for task_id, task in self._tasks.items():
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
                if now - task.updated_at > TASK_CLEANUP_THRESHOLD:
                    to_remove.append(task_id)
        
        for task_id in to_remove:
            del self._tasks[task_id]
        
        if to_remove:
            logger.debug("Cleaned up %d old tasks", len(to_remove))
        
        return len(to_remove)
    
    def list_tasks(self, status: Optional[TaskStatus] = None) -> list:
        """
        List all tasks, optionally filtered by status.
        
        Args:
            status: Optional status filter.
        
        Returns:
            List of TaskInfo dictionaries.
        """
        tasks = self._tasks.values()
        if status:
            tasks = [t for t in tasks if t.status == status]
        return [t.to_dict() for t in tasks]


# ==================================
# Global Instance (Singleton)
# ==================================

_task_manager: Optional[TaskManager] = None


def get_task_manager() -> TaskManager:
    """
    Get the global TaskManager instance.
    
    Creates a new instance if not exists.
    
    Returns:
        TaskManager: The global task manager instance.
    """
    global _task_manager
    if _task_manager is None:
        _task_manager = TaskManager()
    return _task_manager


def init_task_manager() -> TaskManager:
    """
    Initialize the global TaskManager instance.
    
    Returns:
        TaskManager: The initialized task manager.
    """
    global _task_manager
    _task_manager = TaskManager()
    logger.info("TaskManager initialized")
    return _task_manager
