"""
Unit Tests for Chunk Filter Improvements.

Tests the new file filtering and logic boosting functionality
added to prevent localization files from appearing in retrieval results.
"""

import pytest
from app.services.chunk_filter import ChunkFilter


class TestFileTypeDetection:
    """Test file type detection methods."""
    
    def setup_method(self):
        """Initialize ChunkFilter for each test."""
        self.filter = ChunkFilter()
    
    def test_non_logic_file_localization(self):
        """Test that localization files are detected as non-logic."""
        test_cases = [
            "lib/l10n/vi_text.dart",
            "lib/localization/en_text.dart",
            "lib/i18n/strings_zh.dart",
            "assets/strings/app_text.dart",
            "lib/translations/messages.dart",
        ]
        
        for file_path in test_cases:
            assert self.filter.is_non_logic_file(file_path), \
                f"Failed to detect {file_path} as non-logic file"
    
    def test_non_logic_file_assets(self):
        """Test that asset files are detected as non-logic."""
        test_cases = [
            "assets/images/logo.png",
            "assets/icons/menu_icon.svg",
            "assets/fonts/roboto.ttf",
        ]
        
        for file_path in test_cases:
            assert self.filter.is_non_logic_file(file_path), \
                f"Failed to detect {file_path} as non-logic file"
    
    def test_non_logic_file_generated(self):
        """Test that generated files are detected as non-logic."""
        test_cases = [
            "lib/models/user.g.dart",
            "lib/models/product.freezed.dart",
        ]
        
        for file_path in test_cases:
            assert self.filter.is_non_logic_file(file_path), \
                f"Failed to detect {file_path} as non-logic file"
    
    def test_logic_file_controllers(self):
        """Test that controller files are detected as logic files."""
        test_cases = [
            "lib/controllers/wifi_controller.dart",
            "lib/services/camera_service.dart",
            "lib/providers/auth_provider.dart",
            "lib/repositories/user_repository.dart",
        ]
        
        for file_path in test_cases:
            assert self.filter.is_logic_file(file_path), \
                f"Failed to detect {file_path} as logic file"
    
    def test_logic_file_native(self):
        """Test that native files are detected as logic files."""
        test_cases = [
            "android/src/main/kotlin/com/example/WifiHandler.kt",
            "ios/Classes/CameraPlugin.swift",
            "ios/Source/BridgeManager.m",
            "android/src/main/java/com/example/Utils.java",
        ]
        
        for file_path in test_cases:
            assert self.filter.is_logic_file(file_path), \
                f"Failed to detect {file_path} as logic file"
    
    def test_non_logic_file_case_insensitive(self):
        """Test that file detection is case-insensitive."""
        test_cases = [
            "LIB/L10N/vi_text.dart",
            "ASSETS/STRINGS/app_text.dart",
            "lib/I18N/messages.dart",
        ]
        
        for file_path in test_cases:
            assert self.filter.is_non_logic_file(file_path), \
                f"Failed case-insensitive detection for {file_path}"


class TestChunkFiltering:
    """Test the enhanced filter_chunks method."""
    
    def setup_method(self):
        """Initialize ChunkFilter and test data."""
        self.filter = ChunkFilter()
        
        # Create mock chunks with different file types
        self.chunks = [
            {
                "id": "chunk1",
                "score": 0.85,
                "payload": {
                    "content": "class WifiController { void setWifi() {...} }",
                    "file_path": "lib/controllers/wifi_controller.dart",
                }
            },
            {
                "id": "chunk2",
                "score": 0.82,
                "payload": {
                    "content": "const String wifiTitle = 'WiFi Settings';",
                    "file_path": "lib/l10n/vi_text.dart",
                }
            },
            {
                "id": "chunk3",
                "score": 0.78,
                "payload": {
                    "content": "class WifiService { Future<void> connect() {...} }",
                    "file_path": "lib/services/wifi_service.dart",
                }
            },
            {
                "id": "chunk4",
                "score": 0.75,
                "payload": {
                    "content": "fun onMethodCall(call: MethodCall) { when(call.method) {...} }",
                    "file_path": "android/src/main/kotlin/WifiHandler.kt",
                }
            },
            {
                "id": "chunk5",
                "score": 0.70,
                "payload": {
                    "content": "final Map<String, String> translations = {...};",
                    "file_path": "lib/localization/en_text.dart",
                }
            },
        ]
    
    def test_filter_removes_localization_files(self):
        """Test that localization files are filtered out."""
        filtered = self.filter.filter_chunks(
            chunks=self.chunks,
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=True,
            boost_logic_files=False,
        )
        
        # Should remove chunks 2 and 5 (localization files)
        assert len(filtered) == 3, "Should remove 2 localization files"
        
        file_paths = [c["payload"]["file_path"] for c in filtered]
        assert "lib/l10n/vi_text.dart" not in file_paths
        assert "lib/localization/en_text.dart" not in file_paths
    
    def test_filter_disabled_keeps_all_files(self):
        """Test that disabling file filtering keeps all chunks."""
        filtered = self.filter.filter_chunks(
            chunks=self.chunks,
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=False,  # Disabled
            boost_logic_files=False,
        )
        
        # Should keep all chunks
        assert len(filtered) == len(self.chunks)
    
    def test_boost_logic_files_increases_score(self):
        """Test that logic files get score boost."""
        filtered = self.filter.filter_chunks(
            chunks=self.chunks.copy(),  # Copy to avoid modifying original
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=False,  # Focus on boosting only
            boost_logic_files=True,
        )
        
        # Find the chunks with logic files
        wifi_controller = next(c for c in filtered if "wifi_controller.dart" in c["payload"]["file_path"])
        wifi_service = next(c for c in filtered if "wifi_service.dart" in c["payload"]["file_path"])
        wifi_handler = next(c for c in filtered if "WifiHandler.kt" in c["payload"]["file_path"])
        
        # Check that they were boosted
        assert wifi_controller.get("boosted") == True, "Controller should be boosted"
        assert wifi_service.get("boosted") == True, "Service should be boosted"
        assert wifi_handler.get("boosted") == True, "Native handler should be boosted"
        
        # Check score increased (original * 1.15)
        assert wifi_controller["score"] > 0.85, "Score should be boosted from 0.85"
        assert wifi_service["score"] > 0.78, "Score should be boosted from 0.78"
    
    def test_boost_and_filter_combined(self):
        """Test that boosting and filtering work together correctly."""
        filtered = self.filter.filter_chunks(
            chunks=self.chunks.copy(),
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=True,  # Remove localization
            boost_logic_files=True,      # Boost logic files
        )
        
        # Should have 3 chunks (removed 2 localization files)
        assert len(filtered) == 3
        
        # All remaining should be logic files and boosted
        for chunk in filtered:
            file_path = chunk["payload"]["file_path"]
            assert self.filter.is_logic_file(file_path), \
                f"{file_path} should be a logic file"
            assert chunk.get("boosted") == True, \
                f"{file_path} should be boosted"
    
    def test_re_ranking_after_boost(self):
        """Test that chunks are re-ranked after boosting."""
        # Create chunks where boosting would change the order
        test_chunks = [
            {
                "id": "1",
                "score": 0.90,
                "payload": {
                    "content": "text",
                    "file_path": "lib/l10n/vi_text.dart",  # Will be filtered
                }
            },
            {
                "id": "2",
                "score": 0.70,  # Lower score, but will be boosted
                "payload": {
                    "content": "class Controller",
                    "file_path": "lib/controllers/main_controller.dart",
                }
            },
            {
                "id": "3",
                "score": 0.75,  # Medium score, not in logic directory
                "payload": {
                    "content": "class Helper",
                    "file_path": "lib/utils/helper.dart",  # Not a logic file
                }
            },
        ]
        
        filtered = self.filter.filter_chunks(
            chunks=test_chunks,
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=True,
            boost_logic_files=True,
        )
        
        # After filtering and boosting:
        # - chunk 1 removed (localization)
        # - chunk 2 boosted: 0.70 * 1.15 = 0.805
        # - chunk 3 not boosted: 0.75 (not in logic directory)
        # Expected order: [chunk2 (0.805), chunk3 (0.75)]
        
        assert len(filtered) == 2, f"Expected 2 chunks, got {len(filtered)}"
        assert filtered[0]["id"] == "2", "Controller should be first after boost"
        assert filtered[1]["id"] == "3", "Helper should be second"


class TestSessionManagementFiltering:
    """Test existing session management filtering still works."""
    
    def setup_method(self):
        """Initialize ChunkFilter."""
        self.filter = ChunkFilter()
    
    def test_session_mgmt_detection(self):
        """Test that session management code is detected."""
        session_content = """
        void disconnectAllDevice() {
            session.remove();
            cleanup();
        }
        """
        
        assert self.filter.is_pure_session_mgmt(session_content)
    
    def test_wifi_config_not_session_mgmt(self):
        """Test that WiFi config code is not detected as session mgmt."""
        wifi_content = """
        void setWifi(String ssid, String password, bool keepConnect) {
            // Configure WiFi
        }
        """
        
        assert not self.filter.is_pure_session_mgmt(wifi_content)


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    def setup_method(self):
        """Initialize ChunkFilter."""
        self.filter = ChunkFilter()
    
    def test_empty_chunks_list(self):
        """Test filtering with empty chunks list."""
        filtered = self.filter.filter_chunks(
            chunks=[],
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=True,
        )
        
        assert filtered == []
    
    def test_missing_file_path(self):
        """Test handling of chunks with missing file_path."""
        chunks = [
            {
                "id": "chunk1",
                "score": 0.85,
                "payload": {
                    "content": "some code",
                    # file_path is missing
                }
            }
        ]
        
        # Should not crash
        filtered = self.filter.filter_chunks(
            chunks=chunks,
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=True,
        )
        
        # Should keep the chunk (no file_path to filter on)
        assert len(filtered) == 1
    
    def test_score_cap_at_1_0(self):
        """Test that boosted score is capped at 1.0."""
        chunks = [
            {
                "id": "chunk1",
                "score": 0.95,  # Will be boosted to 1.0925, but capped at 1.0
                "payload": {
                    "content": "class Service",
                    "file_path": "lib/services/main_service.dart",
                }
            }
        ]
        
        filtered = self.filter.filter_chunks(
            chunks=chunks,
            domains=set(),
            should_filter_session=False,
            enable_file_filtering=False,
            boost_logic_files=True,
        )
        
        assert filtered[0]["score"] <= 1.0, "Score should be capped at 1.0"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
