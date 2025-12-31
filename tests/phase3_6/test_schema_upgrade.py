"""
Test Suite for Phase 3.6: Multi-Repo Infrastructure.

Tests Schema Upgrade (RichChunkMetadata + RepoConfig).
"""

import pytest
from pydantic import ValidationError

from app.schemas.payload import RichChunkMetadata
from app.schemas.repo_config import RepoConfig, RepoCategory


class TestRichChunkMetadata:
    """Test RichChunkMetadata schema with Phase 3.6 fields."""
    
    def test_minimal_metadata_backward_compatibility(self):
        """Test backward compatibility: repo_url can be None."""
        metadata = RichChunkMetadata(
            file_path="lib/main.dart",
            repo_name="test-repo",
            commit_hash="abc123def456",
            # repo_url is Optional (default=None)
            # repo_category has default="main"
        )
        
        assert metadata.repo_url is None  # Backward compatibility
        assert metadata.repo_category == "main"  # Default value
        assert metadata.file_path == "lib/main.dart"
    
    def test_full_metadata_with_phase36_fields(self):
        """Test new Phase 3.6 fields (repo_url, repo_category)."""
        metadata = RichChunkMetadata(
            file_path="lib/main.dart",
            repo_name="mobile-app",
            commit_hash="abc1234",  # FIX: 7 chars (was 6)
            repo_url="https://gitlab.com/enterprise/mobile-app.git",
            repo_category="main",
            ticket_ids=["M2M-123"],
            commit_messages=["initial commit"],
            intent_summary="Context: [M2M-123] initial commit",
        )
        
        assert metadata.repo_url == "https://gitlab.com/enterprise/mobile-app.git"
        assert metadata.repo_category == "main"
        assert metadata.ticket_ids == ["M2M-123"]
    
    def test_repo_category_dependency(self):
        """Test repo_category with value 'dependency'."""
        metadata = RichChunkMetadata(
            file_path="src/utils.c",
            repo_name="sdk-library",
            commit_hash="def4567",  # FIX: 7 chars (was 6)
            repo_url="https://github.com/user/sdk.git",
            repo_category="dependency",
        )
        
        assert metadata.repo_category == "dependency"
    
    def test_commit_hash_validation(self):
        """Test commit hash length validation."""
        # Valid short hash
        metadata = RichChunkMetadata(
            file_path="lib/main.dart",
            repo_name="test",
            commit_hash="abc1234",  # 7 chars (min)
        )
        assert len(metadata.commit_hash) == 7
        
        # Valid full hash
        metadata_full = RichChunkMetadata(
            file_path="lib/main.dart",
            repo_name="test",
            commit_hash="a" * 40,  # 40 chars (max)
        )
        assert len(metadata_full.commit_hash) == 40
        
        # Invalid: too short
        with pytest.raises(ValidationError):
            RichChunkMetadata(
                file_path="lib/main.dart",
                repo_name="test",
                commit_hash="abc12",  # 5 chars < 7 (min)
            )
        
        # Invalid: too long
        with pytest.raises(ValidationError):
            RichChunkMetadata(
                file_path="lib/main.dart",
                repo_name="test",
                commit_hash="a" * 41,  # 41 chars > 40 (max)
            )


class TestRepoConfig:
    """Test RepoConfig model and RepoCategory enum."""
    
    def test_minimal_repo_config(self):
        """Test RepoConfig with minimal required fields."""
        config = RepoConfig(url="https://github.com/user/repo.git")
        
        assert config.url == "https://github.com/user/repo.git"
        assert config.branch == "main"  # Default
        assert config.category == RepoCategory.MAIN  # Default
        assert config.clone_url is None
        assert config.context_description is None
    
    def test_full_repo_config(self):
        """Test RepoConfig with all fields."""
        config = RepoConfig(
            url="https://gitlab.com/enterprise/mobile-app.git",
            branch="develop",
            category=RepoCategory.MAIN,
            clone_url="https://oauth2:TOKEN@gitlab.com/enterprise/mobile-app.git",
            context_description="Flutter mobile banking app",
        )
        
        assert config.url == "https://gitlab.com/enterprise/mobile-app.git"
        assert config.branch == "develop"
        assert config.category == RepoCategory.MAIN
        assert "oauth2:TOKEN" in config.clone_url
        assert config.context_description == "Flutter mobile banking app"
    
    def test_repo_category_enum_values(self):
        """Test all RepoCategory enum values."""
        assert RepoCategory.MAIN.value == "main"
        assert RepoCategory.DEPENDENCY.value == "dependency"
        assert RepoCategory.INTERNAL_LIB.value == "internal_lib"
    
    def test_repo_category_from_string(self):
        """Test RepoCategory creation from string."""
        config = RepoConfig(
            url="https://github.com/user/sdk.git",
            category=RepoCategory("dependency"),  # From string
        )
        
        assert config.category == RepoCategory.DEPENDENCY
        assert config.category.value == "dependency"
    
    def test_missing_url_raises_error(self):
        """Test that URL is required."""
        with pytest.raises(ValidationError):
            RepoConfig()  # Missing required 'url'
