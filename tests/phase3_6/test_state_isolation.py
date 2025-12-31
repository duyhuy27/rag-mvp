"""
Test Suite for Phase 3.6: State Isolation.

Tests that StateManager correctly handles multiple repos without key collisions.
"""

import pytest
import tempfile
from pathlib import Path

from app.core.state_manager import StateManager
from app.schemas.state import RepoState


class TestStateKeyGeneration:
    """Test state key generation with MD5 sanitization."""
    
    def test_make_repo_key_sanitizes_url(self):
        """Test that _make_repo_key uses MD5 hash to sanitize URL."""
        import hashlib
        
        url = "https://gitlab.com/user/repo.git"
        branch = "main"
        
        expected_hash = hashlib.md5(url.encode()).hexdigest()
        expected_key = f"{expected_hash}_{branch}"
        
        actual_key = StateManager._make_repo_key(url, branch)
        
        assert actual_key == expected_key
        assert "https" not in actual_key  # URL is hashed
        assert "/" not in actual_key  # Special chars removed
        assert ":" not in actual_key
    
    def test_different_urls_produce_different_keys(self):
        """Test that different URLs produce different keys."""
        url_a = "https://gitlab.com/user/repo-a.git"
        url_b = "https://gitlab.com/user/repo-b.git"
        branch = "main"
        
        key_a = StateManager._make_repo_key(url_a, branch)
        key_b = StateManager._make_repo_key(url_b, branch)
        
        assert key_a != key_b
    
    def test_different_branches_produce_different_keys(self):
        """Test that different branches produce different keys."""
        url = "https://gitlab.com/user/repo.git"
        
        key_main = StateManager._make_repo_key(url, "main")
        key_develop = StateManager._make_repo_key(url, "develop")
        
        assert key_main != key_develop


class TestMultiRepoStateIsolation:
    """Test state isolation for multiple repositories."""
    
    @pytest.fixture
    def state_manager(self, tmp_path):
        """Create StateManager with temporary state file."""
        from filelock import FileLock
        
        # Temporarily override state file paths
        state_file = tmp_path / "test_state.json"
        lock_file = tmp_path / "test_state.json.lock"
        
        manager = StateManager()
        manager.state_file = state_file
        manager.lock_file = lock_file
        manager.file_lock = FileLock(str(lock_file), timeout=10)  # FIX: Create new instance
        
        # Initialize empty state
        manager._ensure_state_file_exists()
        
        yield manager
        
        # Cleanup
        if state_file.exists():
            state_file.unlink()
        if lock_file.exists():
            lock_file.unlink()
    
    def test_store_multiple_repo_states(self, state_manager):
        """Test storing state for multiple repos."""
        # Store state for Repo A
        state_manager.update_state(
            repo_url="https://gitlab.com/user/repo-a.git",
            branch="main",
            commit_hash="abc1234",  # FIX: 7 chars
            total_chunks=100,
            ingestion_mode="full",
        )
        
        # Store state for Repo B
        state_manager.update_state(
            repo_url="https://gitlab.com/user/repo-b.git",
            branch="main",
            commit_hash="def4567",  # FIX: 7 chars
            total_chunks=200,
            ingestion_mode="full",
        )
        
        # Verify both states exist
        state_a = state_manager.get_state("https://gitlab.com/user/repo-a.git", "main")
        state_b = state_manager.get_state("https://gitlab.com/user/repo-b.git", "main")
        
        assert state_a is not None
        assert state_b is not None
        assert state_a.last_commit_hash == "abc1234"  # FIX: Match actual value
        assert state_b.last_commit_hash == "def4567"  # FIX: Match actual value
        assert state_a.total_chunks == 100
        assert state_b.total_chunks == 200
    
    def test_update_one_repo_does_not_overwrite_another(self, state_manager):
        """Test that updating Repo A does not affect Repo B state."""
        # Initial state for both repos
        state_manager.update_state(
            "https://gitlab.com/user/repo-a.git", "main", "commit1", 100, "full"
        )
        state_manager.update_state(
            "https://gitlab.com/user/repo-b.git", "main", "commit2", 200, "full"
        )
        
        # Update only Repo A
        state_manager.update_state(
            "https://gitlab.com/user/repo-a.git", "main", "commit1_updated", 150, "incremental"
        )
        
        # Verify Repo A updated
        state_a = state_manager.get_state("https://gitlab.com/user/repo-a.git", "main")
        assert state_a.last_commit_hash == "commit1_updated"
        assert state_a.total_chunks == 150
        
        # Verify Repo B unchanged
        state_b = state_manager.get_state("https://gitlab.com/user/repo-b.git", "main")
        assert state_b.last_commit_hash == "commit2"
        assert state_b.total_chunks == 200
    
    def test_same_repo_different_branches_isolated(self, state_manager):
        """Test that different branches of same repo have separate state."""
        url = "https://gitlab.com/user/repo.git"
        
        # Store state for 'main' branch
        state_manager.update_state(url, "main", "commit_main", 100, "full")
        
        # Store state for 'develop' branch
        state_manager.update_state(url, "develop", "commit_develop", 200, "full")
        
        # Verify both branches have separate state
        state_main = state_manager.get_state(url, "main")
        state_develop = state_manager.get_state(url, "develop")
        
        assert state_main.last_commit_hash == "commit_main"
        assert state_develop.last_commit_hash == "commit_develop"
        assert state_main.total_chunks == 100
        assert state_develop.total_chunks == 200
    
    def test_get_all_states_returns_multiple_repos(self, state_manager):
        """Test get_all_states returns all repository states."""
        # Add 3 different repos
        state_manager.update_state("https://gitlab.com/user/repo-a.git", "main", "abc1234", 100, "full")  # FIX: 7 chars
        state_manager.update_state("https://gitlab.com/user/repo-b.git", "main", "bcd2345", 200, "full")  # FIX: 7 chars
        state_manager.update_state("https://github.com/user/repo-c.git", "develop", "cde3456", 300, "full")  # FIX: 7 chars
        
        all_states = state_manager.get_all_states()
        
        assert len(all_states) == 3
        
        # Verify all repos present
        repo_urls = {state.repo_url for state in all_states.values()}
        assert "https://gitlab.com/user/repo-a.git" in repo_urls
        assert "https://gitlab.com/user/repo-b.git" in repo_urls
        assert "https://github.com/user/repo-c.git" in repo_urls
