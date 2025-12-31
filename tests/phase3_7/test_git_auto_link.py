"""
Phase 3.7.3 Test Suite - Git Auto-Link via Project Patterns.

Tests auto-discovery of project_tag from repository URL using ProjectService patterns.
ALL tests use strict mocking - NO real git clone operations.
"""

import logging
from typing import Dict, Optional
from unittest.mock import MagicMock, patch

import pytest

# Test targets
from app.services.git_ingestor import GitIngestor
from app.services.project_service import ProjectMetadata, ProjectService
from app.schemas.repo_config import RepoConfig, RepoCategory

logger = logging.getLogger(__name__)


# ==================================
# Test Fixtures
# ==================================

@pytest.fixture
def mock_project_service():
    """Mock ProjectService for pattern matching tests."""
    with patch.object(ProjectService, "_load_projects") as mock_load:
        # Setup mock projects with multi-pattern support
        mock_projects = {
            "super_app": ProjectMetadata(
                tag="super_app",
                name="Super App",
                description="Multi-repo Super App project",
                match_patterns={
                    "git": ["vnpt/mobile", "vnpt/backend"],  # Multiple patterns
                    "jira": ["SA"],
                },
            ),
            "payment_gateway": ProjectMetadata(
                tag="payment_gateway",
                name="Payment Gateway",
                description="Payment processing service",
                match_patterns={
                    "git": ["payment-sdk"],
                },
            ),
        }
        mock_load.return_value = mock_projects
        yield mock_load


@pytest.fixture
def git_ingestor_with_config():
    """Create GitIngestor with minimal RepoConfig."""
    def _create(url: str = "https://git.com/vnpt/mobile.git", project_tag: Optional[str] = None):
        config = RepoConfig(
            url=url,
            branch="main",
            category=RepoCategory.MAIN,
            project_tag=project_tag,
        )
        return GitIngestor(repo_config=config)
    return _create


# ==================================
# Test Cases: Auto-Discovery Method
# ==================================

class TestAutoDiscoverProjectTag:
    """Tests for _auto_discover_project_tag method."""

    def test_auto_discover_matches_first_pattern(self, mock_project_service):
        """
        Test Case 1: URL matches first pattern in list.
        
        Setup: Project 'super_app' has patterns ["vnpt/mobile", "vnpt/backend"]
        Input: URL containing "vnpt/mobile"
        Expected: Returns "super_app"
        """
        ingestor = GitIngestor()
        
        result = ingestor._auto_discover_project_tag(
            "https://git.com/vnpt/mobile-app.git"
        )
        
        assert result == "super_app", (
            f"Expected 'super_app' but got '{result}'. "
            "Pattern 'vnpt/mobile' should match 'vnpt/mobile-app.git'"
        )
        logger.info("✅ Test 1 PASSED: First pattern matched correctly")

    def test_auto_discover_matches_second_pattern(self, mock_project_service):
        """
        Test Case 2: Same project matched via SECOND pattern.
        
        Setup: Project 'super_app' has patterns ["vnpt/mobile", "vnpt/backend"]
        Input: URL containing "vnpt/backend"
        Expected: Returns "super_app" (same project!)
        """
        ingestor = GitIngestor()
        
        result = ingestor._auto_discover_project_tag(
            "https://git.com/vnpt/backend-api.git"
        )
        
        assert result == "super_app", (
            f"Expected 'super_app' but got '{result}'. "
            "Pattern 'vnpt/backend' should match 'vnpt/backend-api.git'"
        )
        logger.info("✅ Test 2 PASSED: Second pattern matched same project")

    def test_auto_discover_no_match_returns_none(self, mock_project_service):
        """
        Test Case 3: Unknown repo returns None (not crash!).
        
        Setup: No patterns match the URL
        Input: URL "https://git.com/other/unknown.git"
        Expected: Returns None, logs warning
        """
        ingestor = GitIngestor()
        
        result = ingestor._auto_discover_project_tag(
            "https://git.com/other/unknown.git"
        )
        
        assert result is None, (
            f"Expected None for unknown repo but got '{result}'"
        )
        logger.info("✅ Test 3 PASSED: Unknown repo returns None gracefully")

    def test_auto_discover_empty_url_returns_none(self, mock_project_service):
        """
        Test Case 4: Empty URL handled gracefully.
        
        Input: Empty string or None
        Expected: Returns None, logs warning (no exception)
        """
        ingestor = GitIngestor()
        
        # Test empty string
        result_empty = ingestor._auto_discover_project_tag("")
        assert result_empty is None, "Empty string should return None"
        
        # Test whitespace only
        result_whitespace = ingestor._auto_discover_project_tag("   ")
        assert result_whitespace is None, "Whitespace-only should return None"
        
        logger.info("✅ Test 4 PASSED: Empty/whitespace URLs handled gracefully")

    def test_auto_discover_different_project(self, mock_project_service):
        """
        Test Case 5: Different URL matches different project.
        
        Setup: 'payment_gateway' has pattern ["payment-sdk"]
        Input: URL containing "payment-sdk"
        Expected: Returns "payment_gateway" (NOT super_app)
        """
        ingestor = GitIngestor()
        
        result = ingestor._auto_discover_project_tag(
            "https://github.com/company/payment-sdk-dart.git"
        )
        
        assert result == "payment_gateway", (
            f"Expected 'payment_gateway' but got '{result}'"
        )
        logger.info("✅ Test 5 PASSED: Different project matched correctly")


# ==================================
# Test Cases: Priority Logic
# ==================================

class TestProjectTagPriorityLogic:
    """Tests for priority logic: User Override > Auto-Discovery > None."""

    def test_user_override_takes_priority(self, mock_project_service, git_ingestor_with_config):
        """
        Test Override: User-provided project_tag takes priority.
        
        Setup: URL matches 'super_app' pattern
        Input: project_tag="custom_override" explicitly passed
        Expected: Uses "custom_override" (ignores auto-discovery)
        """
        # Create ingestor with explicit project_tag
        ingestor = git_ingestor_with_config(
            url="https://git.com/vnpt/mobile.git",
            project_tag="custom_override",  # Explicit override
        )
        
        # Access the config's project_tag
        assert ingestor._repo_config.project_tag == "custom_override", (
            "RepoConfig should preserve user-provided project_tag"
        )
        logger.info("✅ Override Test PASSED: User tag preserved in config")

    def test_auto_discovery_when_no_override(self, mock_project_service, git_ingestor_with_config):
        """
        Test Auto-Discovery: Falls back to pattern matching when no override.
        
        Setup: URL matches 'super_app' pattern
        Input: No project_tag in RepoConfig
        Expected: _auto_discover_project_tag returns "super_app"
        """
        ingestor = git_ingestor_with_config(
            url="https://git.com/vnpt/mobile.git",
            project_tag=None,  # No override
        )
        
        # Manually call auto-discovery
        discovered_tag = ingestor._auto_discover_project_tag("https://git.com/vnpt/mobile.git")
        
        assert discovered_tag == "super_app", (
            f"Expected 'super_app' from auto-discovery but got '{discovered_tag}'"
        )
        logger.info("✅ Auto-Discovery Test PASSED: Pattern matching works")


# ==================================
# Test Cases: Super App Multi-Repo Scenario
# ==================================

class TestSuperAppMultiRepoScenario:
    """
    Integration tests for Super App scenario:
    One project with multiple repositories linked via patterns.
    """

    def test_multi_repo_same_project(self, mock_project_service):
        """
        Super App Scenario: Multiple repos -> Same project_tag.
        
        Setup: 
            - Project 'super_app' with patterns ["vnpt/mobile", "vnpt/backend"]
        
        Test:
            - Repo 1: https://git.com/vnpt/mobile.git → super_app
            - Repo 2: https://git.com/vnpt/backend.git → super_app
            - Repo 3: https://git.com/other/unrelated.git → None
        """
        ingestor = GitIngestor()
        
        # Repo 1: Mobile app
        result1 = ingestor._auto_discover_project_tag("https://git.com/vnpt/mobile-flutter.git")
        assert result1 == "super_app", f"Mobile repo should map to super_app, got {result1}"
        
        # Repo 2: Backend API
        result2 = ingestor._auto_discover_project_tag("https://git.com/vnpt/backend-service.git")
        assert result2 == "super_app", f"Backend repo should map to super_app, got {result2}"
        
        # Repo 3: Unrelated
        result3 = ingestor._auto_discover_project_tag("https://git.com/other/unrelated.git")
        assert result3 is None, f"Unrelated repo should return None, got {result3}"
        
        logger.info("✅ Super App Multi-Repo Test PASSED: All repos mapped correctly")


# ==================================
# Test Cases: Edge Cases
# ==================================

class TestEdgeCases:
    """Edge case tests for robustness."""

    def test_case_insensitive_matching(self, mock_project_service):
        """Pattern matching should be case-insensitive."""
        ingestor = GitIngestor()
        
        # Uppercase URL should still match lowercase pattern
        result = ingestor._auto_discover_project_tag(
            "https://git.com/VNPT/MOBILE.git"
        )
        
        assert result == "super_app", (
            "Case-insensitive matching should find 'vnpt/mobile' in 'VNPT/MOBILE'"
        )
        logger.info("✅ Case Insensitivity Test PASSED")

    def test_partial_pattern_match(self, mock_project_service):
        """Pattern embedded in longer path should still match."""
        ingestor = GitIngestor()
        
        # Pattern "vnpt/mobile" should match in full URL
        result = ingestor._auto_discover_project_tag(
            "https://gitlab.enterprise.com/group/subgroup/vnpt/mobile-app-v2.git"
        )
        
        assert result == "super_app", (
            "Partial pattern match should work for nested paths"
        )
        logger.info("✅ Partial Match Test PASSED")

    def test_project_service_exception_handled(self):
        """ProjectService exceptions should not crash ingestion."""
        with patch.object(ProjectService, "__init__", side_effect=Exception("DB Error")):
            ingestor = GitIngestor()
            
            # Should return None and log warning, not raise
            result = ingestor._auto_discover_project_tag("https://any.com/repo.git")
            
            assert result is None, "Should return None when ProjectService fails"
            logger.info("✅ Exception Handling Test PASSED")


# ==================================
# Run Tests
# ==================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--log-cli-level=INFO"])
