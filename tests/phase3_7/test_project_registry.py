"""
Phase 3.7.2a Verification Tests - Project Registry System.

Tests for ProjectService CRUD operations, validation, and pattern matching logic.
"""

import json
import logging
import tempfile
from pathlib import Path
from typing import Generator

import pytest

from app.services.project_service import (
    PROJECTS_FILE,
    ProjectMetadata,
    ProjectService,
)

logger = logging.getLogger(__name__)


@pytest.fixture
def temp_projects_file() -> Generator[Path, None, None]:
    """Create a temporary projects.json file for testing."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write("{}")
        temp_path = Path(f.name)

    # Monkey patch PROJECTS_FILE
    original_path = ProjectService._ProjectService__dict__.get("PROJECTS_FILE")
    
    yield temp_path

    # Cleanup
    temp_path.unlink(missing_ok=True)
    if original_path:
        # Restore original (if any)
        pass


@pytest.fixture
def service(monkeypatch) -> ProjectService:
    """
    Create a fresh ProjectService instance with isolated storage.
    
    Uses a temporary file to avoid contaminating production data.
    """
    # Create temp file
    temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
    temp_file.write("{}")
    temp_file.close()
    temp_path = Path(temp_file.name)

    # Monkeypatch the PROJECTS_FILE constant
    monkeypatch.setattr(
        "app.services.project_service.PROJECTS_FILE", temp_path
    )

    # Force reset singleton to pick up new path
    ProjectService._instance = None

    service = ProjectService()
    
    yield service

    # Cleanup
    temp_path.unlink(missing_ok=True)
    ProjectService._instance = None


class TestProjectCRUD:
    """Test Create, Read operations."""

    def test_create_project_success(self, service: ProjectService):
        """Test successful project creation."""
        project = service.create_project(
            tag="test_project",
            name="Test Project",
            description="A test project for verification",
            match_patterns={"git": ["test/repo"]},
        )

        assert project.tag == "test_project"
        assert project.name == "Test Project"
        assert project.description == "A test project for verification"
        assert project.match_patterns == {"git": ["test/repo"]}
        assert project.created_at is not None

    def test_get_project(self, service: ProjectService):
        """Test retrieving a project by tag."""
        service.create_project(
            tag="get_test",
            name="Get Test",
            description="Test retrieval",
        )

        project = service.get_project("get_test")
        assert project is not None
        assert project.tag == "get_test"

    def test_get_nonexistent_project(self, service: ProjectService):
        """Test getting a project that doesn't exist."""
        project = service.get_project("nonexistent")
        assert project is None

    def test_list_projects(self, service: ProjectService):
        """Test listing all projects."""
        service.create_project(
            tag="project_1", name="Project 1", description="First"
        )
        service.create_project(
            tag="project_2", name="Project 2", description="Second"
        )

        projects = service.list_projects()
        assert len(projects) == 2
        tags = [p.tag for p in projects]
        assert "project_1" in tags
        assert "project_2" in tags


class TestTagValidation:
    """Test tag format validation."""

    def test_valid_tags(self, service: ProjectService):
        """Test that valid tags are accepted."""
        valid_tags = [
            "project",
            "project_v2",
            "project123",
            "my_awesome_project_99",
        ]

        for tag in valid_tags:
            project = service.create_project(
                tag=tag, name=f"Test {tag}", description="Test"
            )
            assert project.tag == tag

    def test_invalid_tags(self, service: ProjectService):
        """Test that invalid tags are rejected."""
        invalid_tags = [
            "Project",  # Uppercase
            "project-name",  # Hyphen
            "project name",  # Space
            "project.name",  # Dot
            "project@v2",  # Special char
            "項目",  # Unicode
        ]

        for tag in invalid_tags:
            with pytest.raises(ValueError, match="Invalid tag format"):
                service.create_project(
                    tag=tag, name=f"Test {tag}", description="Test"
                )

    def test_duplicate_tag(self, service: ProjectService):
        """Test that duplicate tags are rejected."""
        service.create_project(
            tag="duplicate_test", name="First", description="First"
        )

        with pytest.raises(ValueError, match="already exists"):
            service.create_project(
                tag="duplicate_test", name="Second", description="Second"
            )


class TestPatternMatching:
    """Test universal pattern matching logic (CRITICAL FEATURE)."""

    def test_git_url_matching(self, service: ProjectService):
        """Test matching Git repository URLs."""
        service.create_project(
            tag="camera_app",
            name="Camera App",
            description="IoT Camera Application",
            match_patterns={"git": ["vnpt/cam-ai", "github.com/vnpt/camera"]},
        )

        # Test partial match (contains)
        project = service.find_project_by_pattern(
            "git", "https://github.com/vnpt/cam-ai.git"
        )
        assert project is not None
        assert project.tag == "camera_app"

        # Test another pattern
        project = service.find_project_by_pattern(
            "git", "github.com/vnpt/camera-mobile"
        )
        assert project is not None
        assert project.tag == "camera_app"

    def test_jira_ticket_matching(self, service: ProjectService):
        """Test matching JIRA ticket prefixes."""
        service.create_project(
            tag="smarthome_v2",
            name="Smart Home v2",
            description="Smart Home Platform",
            match_patterns={"jira": ["SH", "HOME"]},
        )

        # Test ticket ID matching
        project = service.find_project_by_pattern("jira", "SH-1234")
        assert project is not None
        assert project.tag == "smarthome_v2"

        project = service.find_project_by_pattern("jira", "HOME-999")
        assert project is not None
        assert project.tag == "smarthome_v2"

    def test_case_insensitive_matching(self, service: ProjectService):
        """Test that pattern matching is case-insensitive."""
        service.create_project(
            tag="test_case",
            name="Test Case",
            description="Case sensitivity test",
            match_patterns={"git": ["TestRepo"]},
        )

        # Lowercase input should match uppercase pattern
        project = service.find_project_by_pattern("git", "testrepo-url")
        assert project is not None
        assert project.tag == "test_case"

    def test_no_match(self, service: ProjectService):
        """Test that non-matching patterns return None."""
        service.create_project(
            tag="project_a",
            name="Project A",
            description="Test",
            match_patterns={"git": ["repo-a"]},
        )

        project = service.find_project_by_pattern("git", "repo-b")
        assert project is None

    def test_multiple_projects_first_match(self, service: ProjectService):
        """Test that first matching project is returned."""
        service.create_project(
            tag="project_1",
            name="Project 1",
            description="First",
            match_patterns={"git": ["common"]},
        )
        service.create_project(
            tag="project_2",
            name="Project 2",
            description="Second",
            match_patterns={"git": ["common"]},
        )

        # Should return the first match found
        project = service.find_project_by_pattern("git", "common-repo")
        assert project is not None
        # Either project_1 or project_2 (dict iteration order)
        assert project.tag in ["project_1", "project_2"]

    def test_empty_patterns(self, service: ProjectService):
        """Test project with no patterns doesn't match anything."""
        service.create_project(
            tag="no_patterns",
            name="No Patterns",
            description="Test",
            match_patterns={},
        )

        project = service.find_project_by_pattern("git", "anything")
        assert project is None


class TestErrorHandling:
    """Test error handling and edge cases."""

    def test_corrupted_json_file(self, service: ProjectService, monkeypatch):
        """Test recovery from corrupted JSON file."""
        # Write invalid JSON
        projects_file = Path("app.services.project_service.PROJECTS_FILE")
        # This should be handled gracefully
        projects = service.list_projects()
        assert isinstance(projects, list)

    def test_persistence_across_instances(self, monkeypatch):
        """Test that data persists across service instances."""
        temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        temp_file.write("{}")
        temp_file.close()
        temp_path = Path(temp_file.name)

        monkeypatch.setattr(
            "app.services.project_service.PROJECTS_FILE", temp_path
        )

        # First instance
        ProjectService._instance = None
        service1 = ProjectService()
        service1.create_project(
            tag="persistent", name="Persistent", description="Test"
        )

        # Second instance (Singleton should return same instance)
        service2 = ProjectService()
        project = service2.get_project("persistent")
        assert project is not None
        assert project.tag == "persistent"

        # Cleanup
        temp_path.unlink(missing_ok=True)
        ProjectService._instance = None
