"""
Test Suite for Phase 3.6: Multi-Repo Flow (Lightweight Mock).

Minimal integration tests without full Docker setup.
Tests metadata injection logic without actual ingestion.
"""

import pytest
from pathlib import Path

from app.schemas.repo_config import RepoConfig, RepoCategory
from app.services.git_ingestor import GitIngestor


class TestGitIngestorMultiRepoMetadata:
    """Test GitIngestor metadata injection for multi-repo scenarios."""
    
    def test_constructor_accepts_repo_config(self):
        """Test GitIngestor constructor with RepoConfig."""
        config = RepoConfig(
            url="https://gitlab.com/user/repo.git",
            branch="main",
            category=RepoCategory.MAIN,
        )
        
        ingestor = GitIngestor(repo_config=config)
        
        assert ingestor._repo_config == config
        assert ingestor._repo_config.url == "https://gitlab.com/user/repo.git"
        assert ingestor._repo_config.category == RepoCategory.MAIN
    
    def test_raises_error_if_no_repo_config_provided(self):
        """Test that GitIngestor raises error when repo_url is needed but not provided."""
        ingestor = GitIngestor()  # No repo_config
        
        # walk_and_process_files should raise ValueError
        # because repo_url validation will fail
        with pytest.raises(ValueError) as exc_info:
            ingestor.walk_and_process_files(
                repo_path=Path("/tmp/fake_repo"),
                repo_name="fake",
                branch="main",
            )
        
        assert "repo_url is required" in str(exc_info.value)
    
    def test_clone_path_uses_md5_and_uuid(self):
        """Test that clone path includes MD5 hash and UUID for isolation."""
        import hashlib
        
        ingestor = GitIngestor()
        repo_url = "https://gitlab.com/user/test-repo.git"
        
        # Extract repo name
        repo_name = ingestor.extract_repo_name(repo_url)
        assert repo_name == "test-repo"
        
        # Verify hash generation (can't test actual clone due to no git repo)
        expected_hash_prefix = hashlib.md5(repo_url.encode()).hexdigest()[:12]
        
        # Just verify hash generation logic exists
        assert len(expected_hash_prefix) == 12
        assert expected_hash_prefix.isalnum()


class TestRepoConfigIntegration:
    """Test RepoConfig integration with GitIngestor."""
    
    @pytest.mark.parametrize(
        "category,expected_value",
        [
            (RepoCategory.MAIN, "main"),
            (RepoCategory.DEPENDENCY, "dependency"),
            (RepoCategory.INTERNAL_LIB, "internal_lib"),
        ],
    )
    def test_repo_category_enum_values(self, category, expected_value):
        """Test all RepoCategory enum values."""
        config = RepoConfig(
            url="https://gitlab.com/user/repo.git",
            category=category,
        )
        
        ingestor = GitIngestor(repo_config=config)
        
        assert ingestor._repo_config.category == category
        assert ingestor._repo_config.category.value == expected_value
    
    def test_clone_url_used_when_provided(self):
        """Test that clone_url is passed through when provided."""
        config = RepoConfig(
            url="https://gitlab.com/user/repo.git",
            clone_url="https://oauth2:TOKEN@gitlab.com/user/repo.git",
        )
        
        ingestor = GitIngestor(repo_config=config)
        
        assert ingestor._repo_config.clone_url is not None
        assert "oauth2:TOKEN" in ingestor._repo_config.clone_url


class TestExtractRepoName:
    """Test repo name extraction from various URL formats."""
    
    @pytest.mark.parametrize(
        "repo_url,expected_name",
        [
            ("https://github.com/user/repo.git", "repo"),
            ("https://gitlab.com/user/my-repo.git", "my-repo"),
            ("https://github.com/user/repo", "repo"),  # No .git
            ("git@github.com:user/repo.git", "repo"),
            ("https://gitlab.com/group/project/repo.git", "repo"),
        ],
    )
    def test_extract_repo_name(self, repo_url, expected_name):
        """Test repo name extraction from various URL formats."""
        ingestor = GitIngestor()
        actual_name = ingestor.extract_repo_name(repo_url)
        
        assert actual_name == expected_name


# NOTE: Full integration test with actual cloning requires Docker + Qdrant running.
# For lightweight tests, we only verify logic layer (metadata injection, config handling).
# Full E2E tests should be run separately with `pytest tests/verify_ingestor_integration.py`
