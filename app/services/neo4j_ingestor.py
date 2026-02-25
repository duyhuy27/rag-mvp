"""
Neo4j Ingestion Service.

Ingests parsed code (Dart/Kotlin) into Neo4j graph database with proper
deduplication and relationship tracking for cross-platform code review.

CRITICAL FIX: BridgeKey deduplication uses (name + channel) composite key
to differentiate same method names across different channels.
"""

import logging
from pathlib import Path
from typing import Literal

from app.core.neo4j_driver import Neo4jDriver
from app.services.code_parser import CodeParser, ParseResult

logger = logging.getLogger(__name__)


class Neo4jIngestor:
    """
    Ingest parsed code into Neo4j graph.

    This service orchestrates the ingestion of Dart and Kotlin code
    into the Neo4j graph database. It handles:
    - File node creation
    - Method node creation with relationships
    - BridgeKey node creation with PROPER DEDUPLICATION
    - Cross-platform relationship tracking

    CRITICAL: BridgeKey nodes use (name, channel) composite unique constraint
    to prevent false deduplication when the same method name is used in
    different channels.
    """

    def __init__(self, driver: Neo4jDriver, parser: CodeParser):
        """
        Initialize the ingestor with Neo4j driver and code parser.

        Args:
            driver: Neo4j async driver instance.
            parser: Tree-sitter code parser instance.
        """
        self.driver = driver
        self.parser = parser

    async def ingest_repository(
        self,
        repo_path: str,
        project_type: Literal["flutter", "native"],
        project_tag: str = "default",
        batch_size: int = 50,
    ) -> dict[str, int]:
        """
        Ingest an entire repository into Neo4j.

        Args:
            repo_path: Path to the cloned repository.
            project_type: "flutter" for Dart code, "native" for Kotlin/Swift.
            project_tag: Project identifier for @mentions filtering.
            batch_size: Number of files to process per transaction (default: 50).

        Returns:
            Statistics dictionary with counts of ingested entities.
        """
        logger.info(f"Starting repository ingestion: {repo_path} ({project_type}, tag={project_tag})")

        # Scan for code files
        files = self._scan_code_files(repo_path, project_type)
        logger.info(f"Found {len(files)} code files to ingest")

        stats = {
            "files_processed": 0,
            "methods_created": 0,
            "bridge_keys_created": 0,
            "relationships_created": 0,
            "signal_nodes_created": 0,
        }

        # Process files in batches
        for i in range(0, len(files), batch_size):
            batch = files[i : i + batch_size]
            batch_stats = await self._process_file_batch(batch, project_type, project_tag)

            # Accumulate stats
            for key, value in batch_stats.items():
                stats[key] = stats.get(key, 0) + value

            logger.info(
                f"Batch {i // batch_size + 1}: {len(batch)} files processed"
            )

        logger.info(f"✅ Ingestion complete: {stats}")
        return stats

    async def ingest_single_file(
        self, file_path: str, project_type: Literal["flutter", "native"], project_tag: str = "default"
    ) -> dict[str, int]:
        """
        Ingest a single file into Neo4j.

        Useful for incremental updates (e.g., webhook-triggered ingestion).

        Args:
            file_path: Path to the source file.
            project_type: "flutter" or "native".
            project_tag: Project identifier for @mentions filtering.

        Returns:
            Statistics dictionary.
        """
        logger.info(f"Ingesting single file: {file_path} (tag={project_tag})")

        content = Path(file_path).read_text(encoding="utf-8", errors="ignore")

        # Parse the file
        if project_type == "flutter":
            parse_result = self.parser.parse_dart_file(content, file_path)
        else:
            parse_result = self.parser.parse_kotlin_file(content, file_path)

        # Create graph nodes
        return await self._create_graph_nodes(file_path, parse_result, project_type, project_tag)

    def _scan_code_files(
        self, repo_path: str, project_type: Literal["flutter", "native"]
    ) -> list[str]:
        """
        Scan repository for code files.

        Args:
            repo_path: Root path of the repository.
            project_type: Type of project to determine file extensions.

        Returns:
            List of absolute file paths.
        """
        repo = Path(repo_path)

        if project_type == "flutter":
            # Scan for Dart files
            patterns = ["**/*.dart"]
        else:
            # Scan for Kotlin/Java files
            patterns = ["**/*.kt", "**/*.java"]

        files = []
        for pattern in patterns:
            files.extend([str(f) for f in repo.glob(pattern)])

        # Filter out common exclusions (but keep fixtures for demo)
        excluded_patterns = [
            "build/",
            ".dart_tool/",
            "generated/",
            # NOTE: Removed "test/" to allow ingestion of test fixtures
            # In production, you may want to exclude test files
        ]
        files = [
            f
            for f in files
            if not any(excluded in f for excluded in excluded_patterns)
        ]

        return files

    async def _process_file_batch(
        self, files: list[str], project_type: Literal["flutter", "native"], project_tag: str = "default"
    ) -> dict[str, int]:
        """
        Process a batch of files in a single transaction.

        Args:
            files: List of file paths to process.
            project_type: "flutter" or "native".
            project_tag: Project identifier for @mentions filtering.

        Returns:
            Statistics for this batch.
        """
        batch_stats = {
            "files_processed": 0,
            "methods_created": 0,
            "bridge_keys_created": 0,
            "relationships_created": 0,
            "signal_nodes_created": 0,
        }

        for file_path in files:
            try:
                content = Path(file_path).read_text(encoding="utf-8", errors="ignore")

                # Parse the file
                if project_type == "flutter":
                    parse_result = self.parser.parse_dart_file(content, file_path)
                else:
                    parse_result = self.parser.parse_kotlin_file(content, file_path)

                # Create graph nodes
                file_stats = await self._create_graph_nodes(
                    file_path, parse_result, project_type, project_tag
                )

                # Accumulate stats
                for key, value in file_stats.items():
                    batch_stats[key] = batch_stats.get(key, 0) + value

                batch_stats["files_processed"] += 1

            except Exception as e:
                logger.error(f"Failed to process file {file_path}: {e}")
                continue

        return batch_stats

    async def _create_graph_nodes(
        self,
        file_path: str,
        parse_result: ParseResult,
        project_type: Literal["flutter", "native"],
        project_tag: str = "default",
    ) -> dict[str, int]:
        """
        Create File, Method, and BridgeKey nodes with relationships.

        CRITICAL: BridgeKey nodes use MERGE with (name, channel) to ensure
        proper deduplication across different channels.

        Args:
            file_path: Path to the source file.
            parse_result: Parsed code structure.
            project_type: "flutter" or "native".
            project_tag: Project identifier for @mentions filtering.

        Returns:
            Statistics dictionary.
        """
        # Prepare method data
        methods_data = [
            {
                "name": m.name,
                "line": m.line,
                "signature": m.signature,
            }
            for m in parse_result.methods
        ]

        # Prepare bridge call data (Dart only)
        bridge_calls_data = [
            {
                "channel": bc.channel,
                "method": bc.method,
                "line": bc.line,
                "caller_method": bc.caller_method,
            }
            for bc in parse_result.bridge_calls
        ]

        # Prepare bridge handler data (Kotlin only)
        bridge_handlers_data = [
            {"method": handler} for handler in parse_result.bridge_handlers
        ]
        logger.debug(f"Bridge handlers for {file_path}: {bridge_handlers_data}")
        
        # Prepare enum values data (Signal Nodes)
        enum_values_data = [
            {
                "name": ev.name,
                "enum_class": ev.enum_class,
                "line": ev.line,
                "comment": ev.comment or ""
            }
            for ev in parse_result.enum_values
        ]
        logger.debug(f"Enum values (Signal Nodes) for {file_path}: {len(enum_values_data)}")


        try:
            # 1. Base Query: Create File and Methods
            base_query = """
            MERGE (f:File {path: $file_path})
            SET f.type = $project_type,
                f.project_tag = $project_tag,
                f.last_updated = datetime()

            WITH f
            UNWIND $methods AS method
            MERGE (m:Method {name: method.name, file_path: $file_path})
            SET m.line = method.line,
                m.signature = method.signature,
                m.project_tag = $project_tag
            
            MERGE (f)-[:CONTAINS]->(m)
            RETURN count(m) as methods_created
            """
            
            await self.driver.execute_query(base_query, {
                "file_path": file_path,
                "project_type": project_type,
                "project_tag": project_tag,
                "methods": methods_data
            })

            # 2. Bridge Calls Query (only if we have calls)
            if bridge_calls_data:
                calls_query = """
                UNWIND $bridge_calls AS call
                MERGE (b:BridgeKey {name: call.method, channel: call.channel})
                SET b.last_seen = datetime()
                
                WITH call, b
                MATCH (caller:Method {name: call.caller_method, file_path: $file_path})
                MERGE (caller)-[:CALLS_BRIDGE {line: call.line}]->(b)
                """
                await self.driver.execute_query(calls_query, {
                    "bridge_calls": bridge_calls_data, 
                    "file_path": file_path
                })

            # 3. Bridge Handlers Query (only if we have handlers)
            if bridge_handlers_data:
                handlers_query = """
                UNWIND $bridge_handlers AS handler
                MATCH (b:BridgeKey)
                WHERE toLower(b.name) = toLower(handler.method)
                MATCH (m:Method {file_path: $file_path, name: "onMethodCall"})
                MERGE (b)-[:HANDLED_BY]->(m)
                """
                result = await self.driver.execute_query(handlers_query, {
                    "bridge_handlers": bridge_handlers_data,
                    "file_path": file_path
                })

            # 4. Signal Nodes Query (Semantic Anchors)
            signal_count = 0
            if enum_values_data:
                signals_query = """
                UNWIND $enum_values AS enum_val
                MERGE (s:Signal {name: enum_val.name, enum_class: enum_val.enum_class})
                SET s.line = enum_val.line,
                    s.comment = enum_val.comment,
                    s.file_path = $file_path,
                    s.project_tag = $project_tag,
                    s.last_updated = datetime()
                
                WITH s, enum_val
                MATCH (f:File {path: $file_path})
                MERGE (f)-[:DEFINES_SIGNAL]->(s)
                
                RETURN count(s) as signal_count
                """
                result = await self.driver.execute_query(signals_query, {
                    "enum_values": enum_values_data,
                    "file_path": file_path,
                    "project_tag": project_tag
                })
                
                if result:
                    signal_count = result[0].get('signal_count', 0)
                    logger.info(f"✅ Created {signal_count} Signal nodes from {file_path}")
                
            # 5. Link Bridge Calls to Signal Nodes (INDEPENDENT OF ENUM SECTION)
            # Create TRIGGERS relationships for any method that makes bridge calls
            if bridge_calls_data:
                link_signals_query = """
                UNWIND $bridge_calls AS call
                
                // Find the caller method
                MATCH (caller:Method {name: call.caller_method, file_path: $file_path})
                
                // Find or create Signal node matching the bridge call method name
                MERGE (s:Signal {name: call.method})
                ON CREATE SET 
                    s.project_tag = $project_tag,
                    s.inferred = true,
                    s.last_updated = datetime()
                ON MATCH SET 
                    s.last_updated = datetime()
                
                // Create TRIGGERS relationship
                MERGE (caller)-[t:TRIGGERS]->(s)
                ON CREATE SET 
                    t.channel = call.channel,
                    t.line = call.line,
                    t.created = datetime()
                
                RETURN count(t) as triggers_created
                """
                result = await self.driver.execute_query(link_signals_query, {
                    "bridge_calls": bridge_calls_data,
                    "file_path": file_path,
                    "project_tag": project_tag
                })
                
                if result and result[0].get('triggers_created', 0) > 0:
                    logger.info(f"✅ Created {result[0]['triggers_created']} TRIGGERS relationships from {file_path}")
            
            # 6. Link BridgeKeys to Signals (if both exist)
            if bridge_calls_data:
                link_bridge_to_signal = """
                UNWIND $bridge_calls AS call
                
                // Find BridgeKey and Signal with matching names
                MATCH (b:BridgeKey {name: call.method, channel: call.channel})
                MATCH (s:Signal {name: call.method})
                
                // Create REPRESENTS relationship
                MERGE (b)-[:REPRESENTS]->(s)
                
                RETURN count(*) as represents_created
                """
                await self.driver.execute_query(link_bridge_to_signal, {
                    "bridge_calls": bridge_calls_data
                })

            return {
                "methods_created": len(methods_data),
                "bridge_keys_created": len(bridge_calls_data) + len(bridge_handlers_data),
                "relationships_created": len(bridge_calls_data) + len(bridge_handlers_data),
                "signal_nodes_created": signal_count,
            }

        except Exception as e:
            logger.error(f"Failed to create graph nodes for {file_path}: {e}")
            return {
                "methods_created": 0,
                "bridge_keys_created": 0,
                "relationships_created": 0,
                "signal_nodes_created": 0,
            }

    async def clear_repository(self, repo_path: str) -> None:
        """
        Remove all nodes and relationships for a specific repository.

        Useful for re-ingestion after major code changes.

        Args:
            repo_path: Path to the repository (used as filter).
        """
        query = """
        MATCH (f:File)
        WHERE f.path STARTS WITH $repo_path
        DETACH DELETE f
        """
        await self.driver.execute_query(query, {"repo_path": repo_path})
        logger.info(f"Cleared all data for repository: {repo_path}")
