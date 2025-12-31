"""
Test Suite for Phase 3.6.1: Context Enrichment (Lightweight).

Tests repo_description field in schema only (no GitIngestor imports).
"""

import pytest
from pydantic import ValidationError

from app.schemas.payload import RichChunkMetadata
from app.schemas.repo_config import RepoConfig, RepoCategory


class TestRepoDescriptionSchema:
    """Test repo_description field in RichChunkMetadata schema."""
    
    def test_repo_description_is_optional(self):
        """Test backward compatibility - repo_description can be omitted."""
        metadata = RichChunkMetadata(
            file_path="lib/main.dart",
            repo_name="test-repo",
            commit_hash="abc1234",
        )
        
        assert metadata.repo_description is None
        assert metadata.repo_category == "main"  # Default
    
    def test_repo_description_with_context(self):
        """Test repo_description field với context value."""
        metadata = RichChunkMetadata(
            file_path="lib/payment.dart",
            repo_name="payment-sdk",
            commit_hash="def4567",
            repo_url="https://github.com/vnpt/payment-sdk.git",
            repo_category="dependency",
            repo_description="Payment gateway SDK for VNPT Pay - handles transactions and refunds",
        )
        
        assert metadata.repo_description == "Payment gateway SDK for VNPT Pay - handles transactions and refunds"
        assert metadata.repo_url == "https://github.com/vnpt/payment-sdk.git"
        assert metadata.repo_category == "dependency"
    
    def test_repo_description_examples(self):
        """Test various repo_description use cases."""
        test_cases = [
            ("Core IoT library for device management and monitoring", "internal_lib"),
            ("Authentication service API wrapper with OAuth2 support", "dependency"),
            ("Flutter UI component library - Material Design widgets", "dependency"),
            ("Main mobile banking application for VNPT customers", "main"),
        ]
        
        for idx, (description, category) in enumerate(test_cases):
            metadata = RichChunkMetadata(
                file_path=f"lib/file{idx}.dart",
                repo_name=f"repo-{idx}",
                commit_hash="abc1234",
                repo_url=f"https://github.com/user/repo{idx}.git",
                repo_category=category,
                repo_description=description,
            )
            
            assert metadata.repo_description == description
            assert metadata.repo_category == category
    
    def test_repo_description_none_vs_empty_string(self):
        """Test None vs empty string behavior."""
        # None (default)
        metadata_none = RichChunkMetadata(
            file_path="lib/test1.dart",
            repo_name="test",
            commit_hash="abc1234",
            repo_description=None,
        )
        assert metadata_none.repo_description is None
        
        # Empty string (explicit)
        metadata_empty = RichChunkMetadata(
            file_path="lib/test2.dart",
            repo_name="test",
            commit_hash="abc1234",
            repo_description="",
        )
        assert metadata_empty.repo_description == ""


class TestRepoConfigContextDescription:
    """Test RepoConfig.context_description field."""
    
    def test_context_description_in_repo_config(self):
        """Test RepoConfig với context_description."""
        config = RepoConfig(
            url="https://gitlab.com/enterprise/mobile-app.git",
            branch="develop",
            category=RepoCategory.MAIN,
            context_description="Flutter mobile banking app with payment gateway integration",
        )
        
        assert config.context_description == "Flutter mobile banking app with payment gateway integration"
        assert config.url == "https://gitlab.com/enterprise/mobile-app.git"
        assert config.category == RepoCategory.MAIN
    
    def test_context_description_optional_in_config(self):
        """Test RepoConfig backward compatible - context_description optional."""
        config = RepoConfig(
            url="https://github.com/user/simple-sdk.git",
        )
        
        assert config.context_description is None
        assert config.category == RepoCategory.MAIN  # Default
        assert config.branch == "main"  # Default
    
    def test_context_description_with_different_categories(self):
        """Test context_description với various repo categories."""
        configs = [
            (RepoCategory.MAIN, "Main app - customer facing mobile banking"),
            (RepoCategory.DEPENDENCY, "HTTP client library for API calls"),
            (RepoCategory.INTERNAL_LIB, "Shared utilities for logging and monitoring"),
        ]
        
        for category, description in configs:
            config = RepoConfig(
                url=f"https://github.com/user/{category.value}.git",
                category=category,
                context_description=description,
            )
            
            assert config.context_description == description
            assert config.category == category


# NOTE: Full integration tests (metadata flow GitIngestor → Chunks) require:
# - Docker + Qdrant running
# - FastAPI dependencies installed
# Run those separately với: pytest tests/verify_ingestor_integration.py
