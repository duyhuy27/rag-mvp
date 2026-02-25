"""
Graph Context Builder Service.

Extracts relevant sub-graphs from Neo4j to enrich LLM context with
cross-platform relationships, bridge calls, and code dependencies.

This is the CRITICAL component for Context Injection - feeding graph
knowledge into the LLM to enable intelligent, relationship-aware responses.
"""

import logging
import re
from typing import Any, Optional

from app.core.neo4j_driver import Neo4jDriver
from app.utils.cypher_queries import (
    get_cross_platform_trace,
    get_files_for_bridge_or_signal,
    get_semantic_signal_trace,
)

logger = logging.getLogger(__name__)


class GraphContextBuilder:
    """
    Build graph-enhanced context for LLM prompts.

    This service bridges the gap between vector search (Qdrant) and
    graph relationships (Neo4j), enabling the LLM to understand
    cross-platform dependencies and code structure.
    """

    def __init__(self, neo4j_driver: Neo4jDriver):
        """
        Initialize the graph context builder.

        Args:
            neo4j_driver: Neo4j driver instance for graph queries.
        """
        self.driver = neo4j_driver

    async def extract_subgraph(
        self,
        query: str,
        vector_chunks: list[str],
        project_tags: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """
        Extract relevant sub-graph based on user query and retrieved chunks.

        This is the core Context Injection logic:
        1. Extract code entities (method names, class names) from query + chunks
        2. Query Neo4j for related graph nodes and relationships
        3. Format graph data for LLM consumption

        Args:
            query: The user's natural language query.
            vector_chunks: Retrieved code chunks from Qdrant.
            project_tags: Optional list of project tags for @mentions filtering.

        Returns:
            Dictionary with graph context:
            {
                "cross_platform_traces": [...],
                "bridge_calls": [...],
                "related_methods": [...],
                "graph_summary": "..."
            }
        """
        logger.info("Extracting sub-graph for query: %s (project_tags=%s)", query[:100], project_tags)

        # Step 1: Extract code entities from query and chunks
        entities = self._extract_code_entities(query, vector_chunks)
        logger.debug(f"Extracted entities: {len(entities.get('methods', []))} methods, {len(entities.get('classes', []))} classes")

        # SIMPLIFIED APPROACH: Always try graph if we have project_tags
        # Let entity-based queries run first if entities exist, fallback to bridge query
        has_entities = entities and (entities.get("methods") or entities.get("classes"))
        
        # If no entities and no project_tags, return empty immediately
        if not has_entities and not project_tags:
            logger.debug("No entities and no project tags - returning empty")
            return self._empty_graph_context()
        
        # Continue with entity-based queries if available
        # Fallback to bridge query at the end if no results...

        # Step 2: Query Neo4j for semantic signal traces (NEW APPROACH)
        # Try semantic signals first (better for multi-language tracing)
        signal_traces = []
        if entities["methods"]:
            try:
                signal_traces = await get_semantic_signal_trace(
                    self.driver, 
                    entities["methods"], 
                    project_tags=project_tags
                )
                logger.debug(f"Found {len(signal_traces)} semantic signal traces")
            except Exception as e:
                logger.warning(f"Failed to get semantic traces: {e}")
        
        # Fallback: Try traditional cross-platform traces
        cross_platform_traces = []
        for method_name in entities["methods"]:
            try:
                trace = await get_cross_platform_trace(self.driver, method_name, project_tags=project_tags)
                if trace.get("found"):
                    cross_platform_traces.append(trace)
                    logger.debug(f"Found cross-platform trace for {method_name}")
            except Exception as e:
                logger.warning(f"Failed to get trace for {method_name}: {e}")

        # Step 3: Query for related methods (expanded graph)
        related_methods = await self._query_related_methods(entities["methods"], project_tags)

        # Step 3.5: Get required flow file paths from graph (for gap-fill)
        required_flow_file_paths = []
        if entities["methods"]:
            try:
                # Also derive bridge keys from method names (convention: camelCase → SCREAMING_SNAKE)
                import re
                bridge_keys = []
                for m in entities["methods"]:
                    # camelCase to SCREAMING_SNAKE: setWifiChange -> SET_WIFI_CHANGE
                    snake = re.sub(r'([A-Z])', r'_\1', m).upper().lstrip('_')
                    if snake != m.upper():  # Only add if conversion made sense
                        bridge_keys.append(snake)

                required_flow_file_paths = await get_files_for_bridge_or_signal(
                    driver=self.driver,
                    method_names=entities["methods"],
                    bridge_keys=bridge_keys if bridge_keys else None,
                    project_tags=project_tags,
                )
                if required_flow_file_paths:
                    logger.info(
                        "Graph requires %d file paths for flow: %s",
                        len(required_flow_file_paths),
                        required_flow_file_paths[:5],
                    )
            except Exception as e:
                logger.warning(f"Failed to get flow file paths from graph: {e}")

        # Step 4: Format for LLM (NEW: Include semantic signals)
        formatted_context = self._format_graph_for_llm(
            signal_traces, 
            cross_platform_traces,
            related_methods
        )

        # Attach required flow file paths for gap-fill
        formatted_context["required_flow_file_paths"] = required_flow_file_paths

        logger.info(
            f"Graph context extracted: {len(signal_traces)} signal traces, "
            f"{len(cross_platform_traces)} cross-platform traces, "
            f"{len(related_methods)} related methods, "
            f"{len(required_flow_file_paths)} required flow files"
        )

        # FALLBACK: If entity queries returned nothing, try bridge query
        if not formatted_context.get("has_graph_data") and project_tags:
            logger.info(f"Entity queries empty - falling back to bridge query: {project_tags[:2]}")
            fallback = await self._get_all_bridge_connections(project_tags[:2])
            fallback["required_flow_file_paths"] = required_flow_file_paths
            return fallback

        return formatted_context

    def _extract_code_entities(
        self, query: str, vector_chunks: list[str]
    ) -> dict[str, list[str]]:
        """
        Extract code entities (methods, classes, variables) from text.

        Uses regex patterns to identify code identifiers that might
        exist in the Neo4j graph.

        Args:
            query: User query text.
            vector_chunks: Retrieved code chunks.

        Returns:
            Dict with extracted entities: {"methods": [...], "classes": [...]}
        """
        combined_text = query + " " + " ".join(vector_chunks[:8])  # Sample first 8 chunks (demo)

        # Regex patterns for code entities
        method_pattern = r"\b([a-z][a-zA-Z0-9_]*)\s*\("  # camelCase methods
        class_pattern = r"\b([A-Z][a-zA-Z0-9_]*)\b"  # PascalCase classes

        # Extract methods
        methods = list(set(re.findall(method_pattern, combined_text)))

        # Extract classes (filter out common keywords)
        classes = list(set(re.findall(class_pattern, combined_text)))
        excluded_keywords = {
            "String",
            "Future",
            "List",
            "Map",
            "Set",
            "void",
            "bool",
            "int",
            "double",
            "MethodChannel",
            "Widget",
        }
        classes = [c for c in classes if c not in excluded_keywords]

        logger.debug(f"Extracted entities: {len(methods)} methods, {len(classes)} classes")

        return {
            "methods": methods[:15],  # Limit to top 15 (demo: more entities)
            "classes": classes[:8],   # Top 8 classes
        }

    async def _query_related_methods(self, method_names: list[str], project_tags: Optional[list[str]] = None) -> list[dict]:
        """
        Query Neo4j for methods related to the given method names.

        Finds methods that:
        - Call the same bridge keys
        - Are in the same file
        - Have similar names (heuristic)

        Args:
            method_names: List of method names to query.
            project_tags: Optional list of project tags for filtering.

        Returns:
            List of related method dictionaries.
        """
        if not method_names:
            return []

        # Build project tag filter
        project_filter = "AND ($project_tags IS NULL OR m.project_tag IN $project_tags)" if project_tags else ""

        query = f"""
        // Find methods with the given names
        MATCH (m:Method)
        WHERE m.name IN $method_names {project_filter}

        // Find related methods via bridge keys
        OPTIONAL MATCH (m)-[:CALLS_BRIDGE]->(b:BridgeKey)<-[:CALLS_BRIDGE]-(related:Method)
        WHERE m <> related

        // Find methods in the same file
        OPTIONAL MATCH (f:File)-[:CONTAINS]->(m)
        OPTIONAL MATCH (f)-[:CONTAINS]->(sibling:Method)
        WHERE m <> sibling

        RETURN DISTINCT
            m.name as method_name,
            m.file_path as file_path,
            COLLECT(DISTINCT related.name) as bridge_related,
            COLLECT(DISTINCT sibling.name) as file_siblings
        LIMIT 30
        """

        try:
            result = await self.driver.execute_query(query, {"method_names": method_names, "project_tags": project_tags})
            return result
        except Exception as e:
            logger.error(f"Failed to query related methods: {e}")
            return []

    def _format_graph_for_llm(
        self, 
        signal_traces: list[dict], 
        cross_platform_traces: list[dict],
        related_methods: list[dict]
    ) -> dict[str, Any]:
        """
        Format graph data into LLM-friendly text (ENHANCED with Semantic Signals).

        Args:
            signal_traces: Semantic signal trace results (NEW).
            cross_platform_traces: Traditional cross-platform trace results (FALLBACK).
            related_methods: Related methods from graph.

        Returns:
            Formatted graph context dictionary with semantic anchors.
        """
        # Format SEMANTIC SIGNAL traces (PRIMARY)
        signal_text = []
        for trace in signal_traces:
            signal = trace.get("signal", {})
            signal_text.append(
                f"• {trace['method_name']} (Project: {trace.get('project_tag', 'unknown')})\n"
                f"  → TRIGGERS Signal: {signal.get('name')} (Type: {signal.get('class')})\n"
                f"  → Description: {signal.get('description') or 'N/A'}\n"
                f"  → Channel: {signal.get('channel') or 'Direct call'}\n"
                f"  → File: {trace.get('file_path', 'unknown')}\n"
                f"  → Related Methods: {len(trace.get('related_methods', []))} found"
            )
            
            # Add related methods under this signal
            for related in trace.get('related_methods', [])[:3]:  # Limit to 3 for brevity
                if related.get('name'):
                    signal_text.append(
                        f"     ├─ {related['name']} ({related.get('project', 'unknown')})"
                    )
        
        # Format traditional cross-platform traces (FALLBACK)
        traces_text = []
        for trace in cross_platform_traces:
            traces_text.append(
                f"• {trace['method_name']} (Flutter)\n"
                f"  → Bridge: {trace['channel']}/{trace['bridge_method']}\n"
                f"  → Native: {trace['files'].get('native', 'Not found')}"
            )

        # Format related methods
        related_text = []
        for method in related_methods:
            related_text.append(
                f"• {method.get('method_name')} in {method.get('file_path')}"
            )

        # Build comprehensive summary (NEW FORMAT)
        total_connections = len(signal_traces) + len(cross_platform_traces)
        graph_summary = f"""
🧠 Semantic Analysis:
  - Signal-based traces: {len(signal_traces)}
  - Cross-platform traces: {len(cross_platform_traces)}
  - Related methods: {len(related_methods)}
  - Total connections: {total_connections}

This analysis uses Semantic Signal Nodes to map code flow across layers without line-by-line tracing.
""".strip()

        # Build visualization_queries for demo: method_name + channel to open in Graph Visualization
        seen = set()
        visualization_queries = []
        for t in cross_platform_traces:
            method_name = t.get("method_name")
            channel = t.get("channel") or ""
            if method_name and (method_name, channel) not in seen:
                seen.add((method_name, channel))
                visualization_queries.append({"method_name": method_name, "channel": channel or None})
        for t in signal_traces:
            method_name = t.get("method_name")
            channel = (t.get("signal") or {}).get("channel") or ""
            if method_name and (method_name, channel) not in seen:
                seen.add((method_name, channel))
                visualization_queries.append({"method_name": method_name, "channel": channel or None})

        return {
            "semantic_signals": "\n".join(signal_text) if signal_text else "No semantic signals found",
            "cross_platform_traces": "\n".join(traces_text) if traces_text else "None found",
            "related_methods": "\n".join(related_text[:10]) if related_text else "None found",
            "graph_summary": graph_summary,
            "has_graph_data": total_connections > 0 or len(related_methods) > 0,
            "signal_count": len(signal_traces),
            "trace_count": len(cross_platform_traces),
            "visualization_queries": visualization_queries,
        }

    async def _get_all_bridge_connections(self, project_tags: list[str]) -> dict[str, Any]:
        """Get ALL bridge connections for project (fallback when no entities found)."""
        try:
            query = """
            MATCH (f:File)-[:CALLS]->(b:BridgeKey)
            WHERE ANY(tag IN $project_tags WHERE f.project_tag = tag)
            RETURN b.name as bridge_key, 
                   collect(DISTINCT f.path) as files
            LIMIT 30
            """
            
            results = await self.driver.execute_query(query, {"project_tags": project_tags})
            
            if not results:
                return self._empty_graph_context()
            
            bridge_list = [f"- {r['bridge_key']} (used in {len(r['files'])} files)" for r in results]
            summary = f"Found {len(results)} MethodChannel bridge keys:\n" + "\n".join(bridge_list[:15])
            
            return {
                "cross_platform_traces": bridge_list,
                "related_methods": [],
                "graph_summary": summary,
                "has_graph_data": True,
                "visualization_queries": [],
            }
        except Exception as e:
            logger.error(f"Failed to get bridge connections: {e}")
            return self._empty_graph_context()
    
    def _empty_graph_context(self) -> dict[str, Any]:
        """Return empty graph context when no entities found."""
        return {
            "cross_platform_traces": "No cross-platform traces found",
            "related_methods": "No related methods found",
            "graph_summary": "No graph data available for this query",
            "has_graph_data": False,
            "visualization_queries": [],
        }


# ================================
# Dependency Injection
# ================================

_graph_context_builder: Optional[GraphContextBuilder] = None


async def get_graph_context_builder(neo4j_driver: Neo4jDriver) -> GraphContextBuilder:
    """
    Get or create the global GraphContextBuilder instance.

    Args:
        neo4j_driver: Neo4j driver instance.

    Returns:
        GraphContextBuilder instance.
    """
    global _graph_context_builder

    if _graph_context_builder is None:
        _graph_context_builder = GraphContextBuilder(neo4j_driver)
        logger.info("GraphContextBuilder initialized")

    return _graph_context_builder
