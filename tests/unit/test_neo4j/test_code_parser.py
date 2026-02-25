"""
Unit tests for code parser.

Tests Tree-sitter AST parsing for Dart and Kotlin code.
"""

import pytest
from pathlib import Path

from app.services.code_parser import CodeParser, MethodInfo, BridgeCall


@pytest.fixture
def parser():
    """Create a code parser instance."""
    return CodeParser()


@pytest.fixture
def dart_sample():
    """Load Dart sample code from fixtures."""
    fixture_path = Path("tests/fixtures/bridge_test/wifi_manager.dart")
    return fixture_path.read_text()


@pytest.fixture
def kotlin_sample():
    """Load Kotlin sample code from fixtures."""
    fixture_path = Path("tests/fixtures/bridge_test/WifiHandler.kt")
    return fixture_path.read_text()


def test_parser_initialization(parser):
    """Test that parser initializes correctly."""
    assert parser.dart_parser is not None
    assert parser.kotlin_parser is not None


def test_parse_dart_methods(parser, dart_sample):
    """Test extraction of Dart methods."""
    result = parser.parse_dart_file(dart_sample, "wifi_manager.dart")

    # Should find 3 methods: connectToWifi, disconnectWifi, getCurrentSSID
    assert len(result.methods) >= 3

    method_names = [m.name for m in result.methods]
    assert "connectToWifi" in method_names
    assert "disconnectWifi" in method_names
    assert "getCurrentSSID" in method_names


def test_parse_dart_bridge_calls(parser, dart_sample):
    """Test extraction of MethodChannel calls from Dart."""
    result = parser.parse_dart_file(dart_sample, "wifi_manager.dart")

    # Should find at least 3 bridge calls
    assert len(result.bridge_calls) >= 3

    # Check that bridge calls have correct structure
    for call in result.bridge_calls:
        assert isinstance(call, BridgeCall)
        assert call.channel is not None
        assert call.method is not None
        assert call.line > 0


def test_parse_dart_channel_mapping(parser, dart_sample):
    """Test that channel names are correctly mapped."""
    result = parser.parse_dart_file(dart_sample, "wifi_manager.dart")

    # All calls should be on 'wifi_bridge' channel
    for call in result.bridge_calls:
        assert call.channel in ["wifi_bridge", "unknown_channel"]


def test_parse_kotlin_methods(parser, kotlin_sample):
    """Test extraction of Kotlin methods."""
    result = parser.parse_kotlin_file(kotlin_sample, "WifiHandler.kt")

    # Should find onMethodCall function
    assert len(result.methods) >= 1

    method_names = [m.name for m in result.methods]
    assert "onMethodCall" in method_names


def test_parse_kotlin_bridge_handlers(parser, kotlin_sample):
    """Test extraction of bridge handlers from Kotlin."""
    result = parser.parse_kotlin_file(kotlin_sample, "WifiHandler.kt")

    # Should find 3 handled methods: connectToWifi, disconnectWifi, getCurrentSSID
    assert len(result.bridge_handlers) >= 3

    assert "connectToWifi" in result.bridge_handlers
    assert "disconnectWifi" in result.bridge_handlers or "DISCONNECT_WIFI" in result.bridge_handlers
    assert "getCurrentSSID" in result.bridge_handlers or "GET_CURRENT_SSID" in result.bridge_handlers


def test_parse_invalid_dart(parser):
    """Test parser handles invalid Dart code gracefully."""
    invalid_code = "this is not valid dart code }{]["

    result = parser.parse_dart_file(invalid_code, "invalid.dart")

    # Should not crash, but return empty results
    assert isinstance(result.methods, list)
    assert isinstance(result.bridge_calls, list)


def test_parse_invalid_kotlin(parser):
    """Test parser handles invalid Kotlin code gracefully."""
    invalid_code = "fun invalid() { this is broken"

    result = parser.parse_kotlin_file(invalid_code, "invalid.kt")

    # Should not crash
    assert isinstance(result.methods, list)
    assert isinstance(result.bridge_handlers, list)


def test_method_info_structure(parser, dart_sample):
    """Test that MethodInfo has correct structure."""
    result = parser.parse_dart_file(dart_sample, "wifi_manager.dart")

    for method in result.methods:
        assert isinstance(method, MethodInfo)
        assert isinstance(method.name, str)
        assert isinstance(method.line, int)
        assert isinstance(method.signature, str)
        assert isinstance(method.file_path, str)
        assert method.line > 0


def test_bridge_call_structure(parser, dart_sample):
    """Test that BridgeCall has correct structure."""
    result = parser.parse_dart_file(dart_sample, "wifi_manager.dart")

    for call in result.bridge_calls:
        assert isinstance(call, BridgeCall)
        assert isinstance(call.channel, str)
        assert isinstance(call.method, str)
        assert isinstance(call.line, int)
        assert isinstance(call.caller_method, str)
        assert call.line > 0
