"""
Unit tests for Bridge Indexer.

Tests the scanning, parsing, and registry generation capabilities.
"""

import json
import tempfile
from pathlib import Path

import pytest

from app.core.indexer import BridgeIndexer, BridgePattern


class TestBridgeIndexer:
    """Test suite for BridgeIndexer class."""

    @pytest.fixture
    def test_fixtures_dir(self) -> Path:
        """Get path to test fixtures."""
        return Path(__file__).parent.parent / "fixtures" / "bridge_test"

    @pytest.fixture
    def indexer(self) -> BridgeIndexer:
        """Create indexer instance."""
        return BridgeIndexer()

    def test_scan_dart_files(self, indexer: BridgeIndexer, test_fixtures_dir: Path):
        """Test scanning .dart files for invokeMethod calls."""
        dart_methods = indexer.scan_dart_files(test_fixtures_dir)

        # Should detect 3 methods from wifi_manager.dart
        assert "connectToWifi" in dart_methods
        assert "disconnectWifi" in dart_methods
        assert "getCurrentSSID" in dart_methods

        # Verify file paths are captured
        assert any("wifi_manager.dart" in path for path in dart_methods["connectToWifi"])

    def test_scan_kotlin_files(self, indexer: BridgeIndexer, test_fixtures_dir: Path):
        """Test scanning .kt files for call.method and Constants patterns."""
        kt_methods = indexer.scan_kotlin_files(test_fixtures_dir)

        # Should detect from WifiHandler.kt
        assert "connectToWifi" in kt_methods  # From call.method == "connectToWifi"
        assert "DISCONNECT_WIFI" in kt_methods  # From Constants.Command.DISCONNECT_WIFI
        assert "GET_CURRENT_SSID" in kt_methods  # From Constants.Command.GET_CURRENT_SSID

        # Verify file paths
        assert any("WifiHandler.kt" in path for path in kt_methods["connectToWifi"])

    def test_build_registry(self, indexer: BridgeIndexer, test_fixtures_dir: Path):
        """Test building complete registry from repos."""
        registry = indexer.build_registry(
            dart_repo_paths=[test_fixtures_dir],
            kt_repo_paths=[test_fixtures_dir],
        )

        # Should have connectToWifi as cross-platform method
        assert "connectToWifi" in registry
        assert "dart_paths" in registry["connectToWifi"]
        assert "kt_paths" in registry["connectToWifi"]

        # Verify structure
        assert len(registry["connectToWifi"]["dart_paths"]) > 0
        assert len(registry["connectToWifi"]["kt_paths"]) > 0

    def test_save_and_load_registry(self, indexer: BridgeIndexer, test_fixtures_dir: Path):
        """Test saving registry to JSON and loading it back."""
        # Build registry
        indexer.build_registry(
            dart_repo_paths=[test_fixtures_dir],
            kt_repo_paths=[test_fixtures_dir],
        )

        # Save to temp file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            temp_path = Path(f.name)

        try:
            indexer.save_registry(temp_path)

            # Verify file exists
            assert temp_path.exists()

            # Load and verify
            loaded_registry = BridgeIndexer.load_registry(temp_path)
            assert "connectToWifi" in loaded_registry
            assert "dart_paths" in loaded_registry["connectToWifi"]
            assert "kt_paths" in loaded_registry["connectToWifi"]

        finally:
            # Cleanup
            if temp_path.exists():
                temp_path.unlink()

    def test_bridge_pattern_to_dict(self):
        """Test BridgePattern serialization."""
        pattern = BridgePattern(
            method_name="testMethod",
            dart_paths=["lib/test.dart", "lib/test.dart"],  # Duplicate
            kt_paths=["app/Test.kt"],
        )

        result = pattern.to_dict()

        # Should remove duplicates and sort
        assert result["dart_paths"] == ["lib/test.dart"]
        assert result["kt_paths"] == ["app/Test.kt"]

    def test_skip_directories(self, indexer: BridgeIndexer):
        """Test that skip directories are honored."""
        # Create temp structure with build/ directory
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)

            # Create valid dart file
            valid_dir = tmp_path / "lib"
            valid_dir.mkdir()
            (valid_dir / "valid.dart").write_text('invokeMethod("testMethod")')

            # Create dart file in build/ (should be skipped)
            build_dir = tmp_path / "build"
            build_dir.mkdir()
            (build_dir / "ignored.dart").write_text('invokeMethod("ignoredMethod")')

            # Scan
            methods = indexer.scan_dart_files(tmp_path)

            # Should only find testMethod, not ignoredMethod
            assert "testMethod" in methods
            assert "ignoredMethod" not in methods

    def test_empty_repository(self, indexer: BridgeIndexer):
        """Test handling of empty/non-existent repositories."""
        non_existent = Path("/tmp/does_not_exist_12345")

        dart_methods = indexer.scan_dart_files(non_existent)
        kt_methods = indexer.scan_kotlin_files(non_existent)

        # Should return empty dicts, not crash
        assert dart_methods == {}
        assert kt_methods == {}
