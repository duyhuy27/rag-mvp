"""
Project Registry Service - Universal Project Mapper for Memoria RAG.

Manages project metadata and pattern-based resource discovery.
Supports multi-source mapping (Git, Jira, Docs, etc.)
"""

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)

# Path to projects registry
PROJECTS_FILE = Path(__file__).parent.parent.parent / "data" / "projects.json"

# Tag validation regex: only lowercase, numbers, underscores
TAG_PATTERN = re.compile(r"^[a-z0-9_]+$")


class ProjectMetadata(BaseModel):
    """Project configuration with auto-discovery rules."""

    tag: str = Field(
        ...,
        description="Unique Slug ID (e.g., 'smarthome_v2') - Primary Key",
    )
    name: str = Field(..., description="Human-readable project name")
    description: str = Field(
        ..., description="High-level context for AI reasoning"
    )
    match_patterns: Dict[str, List[str]] = Field(
        default_factory=dict,
        description=(
            "Rules to map external resources. "
            "Key = System Name (git, jira, doc, web...), "
            "Value = List of Patterns. "
            "Example: {'jira': ['SH'], 'git': ['vnpt/cam-ai']}"
        ),
    )
    created_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat(),
        description="UTC timestamp of creation",
    )

    @field_validator("tag")
    @classmethod
    def validate_tag(cls, v: str) -> str:
        """Enforce slug format: lowercase, numbers, underscores only."""
        if not TAG_PATTERN.match(v):
            raise ValueError(
                f"Tag must match pattern ^[a-z0-9_]+$, got: {v}"
            )
        return v


class ProjectService:
    """
    Singleton service for project registry management.
    
    Handles CRUD operations and pattern-based project discovery.
    """

    _instance: Optional["ProjectService"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        """Initialize service and ensure data file exists."""
        if self._initialized:
            return

        # Ensure data directory and file exist
        PROJECTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        if not PROJECTS_FILE.exists():
            PROJECTS_FILE.write_text("{}")
            logger.info("Initialized empty projects registry at %s", PROJECTS_FILE)

        self._initialized = True

    def _load_projects(self) -> Dict[str, ProjectMetadata]:
        """Load projects from JSON file with error handling."""
        try:
            data = json.loads(PROJECTS_FILE.read_text())
            return {
                tag: ProjectMetadata(**project_data)
                for tag, project_data in data.items()
            }
        except json.JSONDecodeError as e:
            logger.error("Failed to parse projects.json: %s", e)
            return {}
        except Exception as e:
            logger.error("Error loading projects: %s", e)
            return {}

    def _save_projects(self, projects: Dict[str, ProjectMetadata]) -> None:
        """Atomic save to JSON file."""
        try:
            data = {tag: project.model_dump() for tag, project in projects.items()}
            PROJECTS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False))
            logger.info("Saved %d projects to registry", len(projects))
        except Exception as e:
            logger.error("Failed to save projects: %s", e)
            raise

    def create_project(
        self,
        tag: str,
        name: str,
        description: str,
        match_patterns: Optional[Dict[str, List[str]]] = None,
    ) -> ProjectMetadata:
        """
        Create a new project with validation.
        
        Args:
            tag: Unique slug identifier (a-z0-9_)
            name: Human-readable name
            description: Context for AI reasoning
            match_patterns: Auto-discovery rules per system
            
        Returns:
            Created ProjectMetadata
            
        Raises:
            ValueError: If tag already exists or invalid format
        """
        # Validate tag format (also done by Pydantic, but explicit check)
        if not TAG_PATTERN.match(tag):
            raise ValueError(f"Invalid tag format: {tag}. Must match ^[a-z0-9_]+$")

        projects = self._load_projects()

        # Check for duplicates
        if tag in projects:
            raise ValueError(f"Project with tag '{tag}' already exists")

        # Create project
        project = ProjectMetadata(
            tag=tag,
            name=name,
            description=description,
            match_patterns=match_patterns or {},
        )

        # Save atomically
        projects[tag] = project
        self._save_projects(projects)

        logger.info("Created project: %s ('%s')", tag, name)
        return project

    def get_project(self, tag: str) -> Optional[ProjectMetadata]:
        """Retrieve project by tag."""
        projects = self._load_projects()
        return projects.get(tag)

    def list_projects(self) -> List[ProjectMetadata]:
        """List all projects."""
        projects = self._load_projects()
        return list(projects.values())

    def find_project_by_pattern(
        self, system: str, value: str
    ) -> Optional[ProjectMetadata]:
        """
        Find project using pattern matching.
        
        Checks if `value` contains or starts with any pattern
        in project.match_patterns[system].
        
        Args:
            system: Source system (e.g., 'git', 'jira', 'doc')
            value: Value to match (e.g., repo URL, ticket prefix)
            
        Returns:
            First matching ProjectMetadata or None
            
        Examples:
            >>> find_project_by_pattern("git", "https://github.com/vnpt/cam-ai")
            # Returns project with git pattern "vnpt/cam-ai"
            
            >>> find_project_by_pattern("jira", "SH-1234")
            # Returns project with jira pattern "SH"
        """
        projects = self._load_projects()

        for project in projects.values():
            patterns = project.match_patterns.get(system, [])
            for pattern in patterns:
                # Match if value contains pattern (case-insensitive)
                if pattern.lower() in value.lower():
                    logger.debug(
                        "Matched project '%s' via pattern '%s' in %s",
                        project.tag,
                        pattern,
                        system,
                    )
                    return project

        logger.debug("No project matched for %s: %s", system, value)
        return None
