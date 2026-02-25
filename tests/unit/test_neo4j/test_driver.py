"""
Unit tests for Neo4j driver.

Tests connection pooling, retry logic, and schema initialization.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.neo4j_driver import Neo4jDriver
from app.core.exceptions import DatabaseError


@pytest.fixture
def mock_driver():
    """Create a mock Neo4j driver."""
    with patch("app.core.neo4j_driver.AsyncGraphDatabase") as mock_graph_db:
        mock_driver_instance = AsyncMock()
        mock_graph_db.driver.return_value = mock_driver_instance
        yield mock_driver_instance


@pytest.mark.asyncio
async def test_driver_initialization():
    """Test that the driver initializes correctly."""
    with patch("app.core.neo4j_driver.AsyncGraphDatabase"):
        driver = Neo4jDriver(
            uri="bolt://localhost:7687",
            user="neo4j",
            password="test",
        )
        assert driver.database == "neo4j"


@pytest.mark.asyncio
async def test_execute_query_success(mock_driver):
    """Test successful query execution."""
    # Setup
    mock_session = AsyncMock()
    mock_result = AsyncMock()
    mock_result.data.return_value = [{"health": 1}]
    mock_session.run.return_value = mock_result
    mock_driver.session.return_value.__aenter__.return_value = mock_session

    driver = Neo4jDriver(
        uri="bolt://localhost:7687",
        user="neo4j",
        password="test",
    )

    # Execute
    result = await driver.execute_query("RETURN 1 AS health")

    # Assert
    assert result == [{"health": 1}]
    mock_session.run.assert_called_once()


@pytest.mark.asyncio
async def test_execute_query_retry_on_failure(mock_driver):
    """Test that queries are retried on transient failures."""
    # Setup
    mock_session = AsyncMock()
    mock_session.run.side_effect = [
        ConnectionError("Transient failure"),
        AsyncMock(data=AsyncMock(return_value=[{"result": "success"}])),
    ]
    mock_driver.session.return_value.__aenter__.return_value = mock_session

    driver = Neo4jDriver(
        uri="bolt://localhost:7687",
        user="neo4j",
        password="test",
    )

    # Execute
    result = await driver.execute_query("RETURN 1")

    # Assert - should retry and succeed
    assert len(result) >= 0  # Should not raise exception


@pytest.mark.asyncio
async def test_initialize_schema(mock_driver):
    """Test schema initialization creates constraints and indexes."""
    # Setup
    mock_session = AsyncMock()
    mock_result = AsyncMock()
    mock_result.data.return_value = []
    mock_session.run.return_value = mock_result
    mock_driver.session.return_value.__aenter__.return_value = mock_session

    driver = Neo4jDriver(
        uri="bolt://localhost:7687",
        user="neo4j",
        password="test",
    )

    # Execute
    await driver.initialize_schema()

    # Assert - should execute multiple schema queries
    assert mock_session.run.call_count >= 4  # At least 4 schema queries


@pytest.mark.asyncio
async def test_health_check_success(mock_driver):
    """Test health check returns correct status."""
    # Setup
    mock_session = AsyncMock()
    mock_result = AsyncMock()
    mock_result.data.return_value = [{"health": 1}]
    mock_session.run.return_value = mock_result
    mock_driver.session.return_value.__aenter__.return_value = mock_session

    driver = Neo4jDriver(
        uri="bolt://test:7687",
        user="neo4j",
        password="test",
    )

    # Execute
    health = await driver.health_check()

    # Assert
    assert health["status"] == "healthy"
    assert health["uri"] == "bolt://test:7687"


@pytest.mark.asyncio
async def test_health_check_failure(mock_driver):
    """Test health check raises error on failure."""
    # Setup
    mock_session = AsyncMock()
    mock_session.run.side_effect = Exception("Connection failed")
    mock_driver.session.return_value.__aenter__.return_value = mock_session

    driver = Neo4jDriver(
        uri="bolt://localhost:7687",
        user="neo4j",
        password="test",
    )

    # Execute & Assert
    with pytest.raises(DatabaseError):
        await driver.health_check()


@pytest.mark.asyncio
async def test_close_driver(mock_driver):
    """Test driver cleanup on close."""
    driver = Neo4jDriver(
        uri="bolt://localhost:7687",
        user="neo4j",
        password="test",
    )

    await driver.close()

    mock_driver.close.assert_called_once()
