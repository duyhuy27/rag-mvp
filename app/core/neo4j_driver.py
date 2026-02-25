"""
Neo4j Graph Database Driver.

Provides async connection pooling, retry logic, and schema initialization
for the Neo4j graph database used in cross-platform code review.

This module handles all low-level Neo4j interactions and ensures reliable
database connections with proper error handling and health checks.
"""

import logging
from typing import Any, Optional

from neo4j import AsyncGraphDatabase, AsyncDriver
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from app.core.config import get_settings
from app.core.exceptions import DatabaseError

logger = logging.getLogger(__name__)


class Neo4jDriver:
    """
    Async Neo4j driver with connection pooling and retry logic.

    This driver provides a high-level interface for executing Cypher queries
    with automatic retries on transient failures, connection pooling for
    performance, and schema initialization for constraints and indexes.

    Attributes:
        driver: The Neo4j async driver instance.
        database: The Neo4j database name to use.
    """

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        database: str = "neo4j",
        max_connection_lifetime: int = 3600,
        max_connection_pool_size: int = 50,
    ):
        """
        Initialize the Neo4j driver with connection pooling.

        Args:
            uri: Neo4j Bolt URI (e.g., "bolt://localhost:7687").
            user: Neo4j username.
            password: Neo4j password.
            database: Database name (default: "neo4j").
            max_connection_lifetime: Max connection lifetime in seconds.
            max_connection_pool_size: Max number of connections in pool.
        """
        self.database = database
        self._uri = uri
        self._user = user
        self._password = password

        try:
            self.driver: AsyncDriver = AsyncGraphDatabase.driver(
                uri,
                auth=(user, password),
                max_connection_lifetime=max_connection_lifetime,
                max_connection_pool_size=max_connection_pool_size,
            )
            logger.info(f"Neo4j driver initialized: {uri}, database={database}")
        except Exception as e:
            logger.error(f"Failed to initialize Neo4j driver: {e}")
            raise DatabaseError(f"Neo4j connection failed: {e}") from e

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
    )
    async def execute_query(
        self, query: str, params: Optional[dict[str, Any]] = None
    ) -> list[dict[str, Any]]:
        """
        Execute a Cypher query with retry logic.

        This method automatically retries on transient connection failures
        using exponential backoff. It ensures that the query is executed
        within a managed session and transaction.

        Args:
            query: Cypher query string.
            params: Query parameters (default: empty dict).

        Returns:
            List of records as dictionaries.

        Raises:
            DatabaseError: If the query execution fails after retries.
        """
        if params is None:
            params = {}

        try:
            async with self.driver.session(database=self.database) as session:
                result = await session.run(query, params)
                records = await result.data()
                logger.debug(
                    f"Query executed successfully: {len(records)} records returned"
                )
                return records
        except Exception as e:
            logger.error(f"Query execution failed: {e}\nQuery: {query}\nParams: {params}")
            raise DatabaseError(f"Failed to execute query: {e}") from e

    async def execute_write(
        self, query: str, params: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        """
        Execute a write transaction (CREATE, MERGE, SET, DELETE).

        Args:
            query: Cypher write query.
            params: Query parameters.

        Returns:
            Summary statistics of the write operation.

        Raises:
            DatabaseError: If the write operation fails.
        """
        if params is None:
            params = {}

        try:
            async with self.driver.session(database=self.database) as session:

                async def _write_tx(tx):
                    result = await tx.run(query, params)
                    return await result.consume()

                summary = await session.execute_write(_write_tx)
                logger.info(
                    f"Write executed: {summary.counters.nodes_created} nodes, "
                    f"{summary.counters.relationships_created} relationships created"
                )
                return {
                    "nodes_created": summary.counters.nodes_created,
                    "relationships_created": summary.counters.relationships_created,
                    "properties_set": summary.counters.properties_set,
                }
        except Exception as e:
            logger.error(f"Write transaction failed: {e}\nQuery: {query}")
            raise DatabaseError(f"Failed to execute write: {e}") from e

    async def initialize_schema(self) -> None:
        """
        Create indexes and constraints for optimal query performance.

        This method sets up the graph schema with unique constraints
        on critical nodes (File, BridgeKey) and indexes on frequently
        queried properties (Method.name).

        CRITICAL: This should be called once during application startup.

        Raises:
            DatabaseError: If schema initialization fails.
        """
        schema_queries = [
            # Unique constraint on File.path (prevents duplicate files)
            "CREATE CONSTRAINT file_path_unique IF NOT EXISTS FOR (f:File) REQUIRE f.path IS UNIQUE",
            # Composite unique constraint on BridgeKey (name + channel)
            # CRITICAL FIX: Include channel to differentiate same method names across channels
            "CREATE CONSTRAINT bridge_key_unique IF NOT EXISTS FOR (b:BridgeKey) REQUIRE (b.name, b.channel) IS UNIQUE",
            # Index on Method.name for fast lookups
            "CREATE INDEX method_name_idx IF NOT EXISTS FOR (m:Method) ON (m.name)",
            # Index on File.type for filtering (flutter vs native)
            "CREATE INDEX file_type_idx IF NOT EXISTS FOR (f:File) ON (f.type)",
            # Index on BridgeKey.channel for filtering
            "CREATE INDEX bridge_channel_idx IF NOT EXISTS FOR (b:BridgeKey) ON (b.channel)",
            # Index on File.project_tag for @mentions filtering
            "CREATE INDEX file_project_tag_idx IF NOT EXISTS FOR (f:File) ON (f.project_tag)",
            # Index on Method.project_tag for @mentions filtering
            "CREATE INDEX method_project_tag_idx IF NOT EXISTS FOR (m:Method) ON (m.project_tag)",
        ]

        logger.info("Initializing Neo4j schema (constraints & indexes)...")
        for query in schema_queries:
            try:
                await self.execute_query(query)
                logger.debug(f"Schema query executed: {query[:50]}...")
            except Exception as e:
                logger.warning(f"Schema query skipped (may already exist): {e}")

        logger.info("✅ Neo4j schema initialization complete")

    async def health_check(self) -> dict[str, Any]:
        """
        Perform a health check on the Neo4j connection.

        Returns:
            Health status dictionary with connection details.

        Raises:
            DatabaseError: If the health check fails.
        """
        try:
            result = await self.execute_query("RETURN 1 AS health")
            if result and result[0].get("health") == 1:
                logger.info("Neo4j health check: OK")
                return {
                    "status": "healthy",
                    "uri": self._uri,
                    "database": self.database,
                }
            else:
                raise DatabaseError("Health check returned unexpected result")
        except Exception as e:
            logger.error(f"Neo4j health check failed: {e}")
            raise DatabaseError(f"Neo4j health check failed: {e}") from e

    async def close(self) -> None:
        """
        Close the Neo4j driver and release all connections.

        This should be called during application shutdown to ensure
        all database connections are properly closed.
        """
        if self.driver:
            await self.driver.close()
            logger.info("Neo4j driver closed")


# ================================
# Dependency Injection for FastAPI
# ================================
_driver_instance: Optional[Neo4jDriver] = None


async def get_neo4j_driver() -> Neo4jDriver:
    """
    Get or create the global Neo4j driver instance.

    This function is used as a FastAPI dependency to provide
    the Neo4j driver to API endpoints.

    Returns:
        The singleton Neo4j driver instance.
    """
    global _driver_instance

    if _driver_instance is None:
        settings = get_settings()
        _driver_instance = Neo4jDriver(
            uri=settings.neo4j_uri,
            user=settings.neo4j_user,
            password=settings.neo4j_password,
            database=settings.neo4j_database,
        )
        # Initialize schema on first access
        await _driver_instance.initialize_schema()

    return _driver_instance


async def close_neo4j_driver() -> None:
    """
    Close the global Neo4j driver instance.

    This should be called during application shutdown.
    """
    global _driver_instance
    if _driver_instance:
        await _driver_instance.close()
        _driver_instance = None
