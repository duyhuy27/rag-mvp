"""
Unit tests for Cypher query utilities.

Tests cross-platform trace, ghost bridge detection, and impact analysis.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.utils.cypher_queries import (
    get_cross_platform_trace,
    detect_ghost_bridges,
    get_bridge_statistics,
    get_impact_analysis,
)


@pytest.fixture
def mock_driver():
    """Create a mock Neo4j driver."""
    driver = AsyncMock()
    return driver


@pytest.mark.asyncio
async def test_get_cross_platform_trace_found(mock_driver):
    """Test successful cross-platform trace retrieval."""
    # Setup
    mock_driver.execute_query.return_value = [
        {
            "nodes": [
                {"id": "1", "labels": ["Method"], "name": "connectToWifi"},
                {"id": "2", "labels": ["BridgeKey"], "name": "wifi_bridge"},
                {"id": "3", "labels": ["Method"], "name": "onMethodCall"},
            ],
            "edges": [
                {"type": "CALLS_BRIDGE"},
                {"type": "HANDLED_BY"},
            ],
            "flutter_file": "lib/wifi_manager.dart",
            "native_file": "android/WifiHandler.kt",
            "channel": "wifi_bridge",
            "bridge_method": "connectToWifi",
        }
    ]

    # Execute
    result = await get_cross_platform_trace(mock_driver, "connectToWifi")

    # Assert
    assert result["found"] is True
    assert result["method_name"] == "connectToWifi"
    assert result["channel"] == "wifi_bridge"
    assert "flutter" in result["files"]
    assert "native" in result["files"]


@pytest.mark.asyncio
async def test_get_cross_platform_trace_not_found(mock_driver):
    """Test trace retrieval when no path exists."""
    # Setup
    mock_driver.execute_query.return_value = []

    # Execute
    result = await get_cross_platform_trace(mock_driver, "nonexistent")

    # Assert
    assert result["found"] is False
    assert "message" in result


@pytest.mark.asyncio
async def test_detect_ghost_bridges_found(mock_driver):
    """Test ghost bridge detection with results."""
    # Setup
    mock_driver.execute_query.return_value = [
        {
            "bridge_method": "connectToWifi",
            "channel": "wifi_bridge",
            "flutter_method": "connectToWifi",
            "flutter_file": "lib/wifi_manager.dart",
            "line": 6,
            "call_count": 1,
        }
    ]

    # Execute
    result = await detect_ghost_bridges(mock_driver)

    # Assert
    assert len(result) == 1
    assert result[0]["bridge_method"] == "connectToWifi"
    assert result[0]["severity"] == "HIGH"
    assert "message" in result[0]


@pytest.mark.asyncio
async def test_detect_ghost_bridges_none_found(mock_driver):
    """Test ghost bridge detection when codebase is healthy."""
    # Setup
    mock_driver.execute_query.return_value = []

    # Execute
    result = await detect_ghost_bridges(mock_driver)

    # Assert
    assert len(result) == 0


@pytest.mark.asyncio
async def test_get_bridge_statistics(mock_driver):
    """Test bridge statistics retrieval."""
    # Setup
    mock_driver.execute_query.return_value = [
        {
            "total_bridges": 10,
            "handled_bridges": 9,
            "called_bridges": 10,
            "ghost_count": 1,
            "coverage_percentage": 90.0,
        }
    ]

    # Execute
    result = await get_bridge_statistics(mock_driver)

    # Assert
    assert result["total_bridges"] == 10
    assert result["handled_bridges"] == 9
    assert result["ghost_bridges"] == 1
    assert result["coverage_percentage"] == 90.0
    assert result["health_status"] == "AT_RISK"  # Has 1 ghost bridge


@pytest.mark.asyncio
async def test_get_bridge_statistics_healthy(mock_driver):
    """Test statistics for a healthy codebase."""
    # Setup
    mock_driver.execute_query.return_value = [
        {
            "total_bridges": 10,
            "handled_bridges": 10,
            "called_bridges": 10,
            "ghost_count": 0,
            "coverage_percentage": 100.0,
        }
    ]

    # Execute
    result = await get_bridge_statistics(mock_driver)

    # Assert
    assert result["health_status"] == "HEALTHY"


@pytest.mark.asyncio
async def test_get_impact_analysis(mock_driver):
    """Test impact analysis for changed files."""
    # Setup
    mock_driver.execute_query.return_value = [
        {
            "changed_file": "lib/wifi_manager.dart",
            "changed_method": "connectToWifi",
            "downstream_impact": [
                {
                    "type": "downstream",
                    "bridge": "connectToWifi",
                    "channel": "wifi_bridge",
                    "affected_method": "onMethodCall",
                    "affected_file": "android/WifiHandler.kt",
                }
            ],
            "upstream_impact": [],
        }
    ]

    # Execute
    result = await get_impact_analysis(
        mock_driver, ["lib/wifi_manager.dart"]
    )

    # Assert
    assert "changed_files" in result
    assert len(result["downstream_impacts"]) > 0
    assert result["downstream_impacts"][0]["bridge"] == "connectToWifi"


@pytest.mark.asyncio
async def test_get_cross_platform_trace_with_channel(mock_driver):
    """Test trace retrieval with channel filter."""
    # Setup
    mock_driver.execute_query.return_value = [
        {
            "nodes": [],
            "edges": [],
            "flutter_file": "lib/wifi_manager.dart",
            "native_file": "android/WifiHandler.kt",
            "channel": "wifi_bridge",
            "bridge_method": "connectToWifi",
        }
    ]

    # Execute
    result = await get_cross_platform_trace(
        mock_driver, "connectToWifi", channel="wifi_bridge"
    )

    # Assert
    assert result["found"] is True
    assert result["channel"] == "wifi_bridge"
    
    # Verify channel was passed in query parameters
    call_args = mock_driver.execute_query.call_args
    assert call_args[0][1]["channel"] == "wifi_bridge"
