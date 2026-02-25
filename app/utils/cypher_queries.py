"""
Cypher Query Utilities for Neo4j Graph Analysis.

Provides pre-defined Cypher queries for cross-platform code review:
- Cross-platform trace (Flutter → Native)
- Ghost Bridge Detection (unimplemented bridge calls)
- Impact analysis queries

These queries power the "WOW" demo and critical code review features.
"""

import logging
from typing import Any, Optional

from app.core.neo4j_driver import Neo4jDriver

logger = logging.getLogger(__name__)

# Channels that are typically API/variable names, not hard MethodChannel names. Skip for ghost bridge reporting.
BLACKLIST_CHANNELS = frozenset({"indirect", "api", "http", "dio"})


async def has_native_nodes(driver: Neo4jDriver) -> bool:
    """
    Return True if the graph contains any Android/iOS (native) code.

    Used to disable Ghost Bridge reporting when the graph has no native handlers
    (reporting would be false positives).
    """
    query = """
    MATCH (f:File)
    WHERE toLower(f.path) CONTAINS 'android' OR toLower(f.path) CONTAINS 'ios'
    RETURN count(f) as c
    LIMIT 1
    """
    try:
        result = await driver.execute_query(query, {})
        if result and result[0].get("c", 0) > 0:
            return True
    except Exception as e:
        logger.debug("has_native_nodes check failed: %s", e)
    return False


def _is_channel_blacklisted(channel: Optional[str]) -> bool:
    """True if channel should be ignored for ghost bridge (e.g. api, http, dio)."""
    if not channel:
        return False
    return channel.lower().strip() in BLACKLIST_CHANNELS


async def get_semantic_signal_trace(
    driver: Neo4jDriver, method_names: list[str], project_tags: Optional[list[str]] = None
) -> list[dict[str, Any]]:
    """
    Get semantic traces using Signal Nodes (Semantic Anchors).
    
    This query uses the new Signal-based architecture to trace code flow
    without relying on line-by-line Native handler detection.
    
    Flow: Method -[:TRIGGERS]-> Signal <-[:TRIGGERED_BY]- Other Methods
    
    Args:
        driver: Neo4j driver instance.
        method_names: List of method names to find signals for.
        project_tags: Optional list of project tags for filtering.
        
    Returns:
        List of signal traces with related methods and concepts.
    """
    project_filter = "AND ($project_tags IS NULL OR m.project_tag IN $project_tags)" if project_tags else ""
    
    query = f"""
    // Find methods that trigger signals
    MATCH (m:Method)-[t:TRIGGERS]->(s:Signal)
    WHERE m.name IN $method_names {project_filter}
    
    // Find related methods that also trigger the same signal
    OPTIONAL MATCH (related:Method)-[:TRIGGERS]->(s)
    WHERE m <> related
    
    // Get file information
    OPTIONAL MATCH (f:File)-[:CONTAINS]->(m)
    OPTIONAL MATCH (related_file:File)-[:CONTAINS]->(related)
    
    // Get BridgeKey representation if exists
    OPTIONAL MATCH (b:BridgeKey)-[:REPRESENTS]->(s)
    
    RETURN 
        m.name as method_name,
        m.project_tag as project_tag,
        f.path as file_path,
        s.name as signal_name,
        s.enum_class as signal_class,
        s.comment as signal_description,
        b.channel as bridge_channel,
        COLLECT(DISTINCT {{
            name: related.name,
            project: related.project_tag,
            file: related_file.path
        }}) as related_methods
    ORDER BY s.name
    """
    
    try:
        result = await driver.execute_query(query, {
            "method_names": method_names,
            "project_tags": project_tags
        })
        
        traces = []
        for record in result:
            traces.append({
                "method_name": record.get("method_name"),
                "project_tag": record.get("project_tag"),
                "file_path": record.get("file_path"),
                "signal": {
                    "name": record.get("signal_name"),
                    "class": record.get("signal_class"),
                    "description": record.get("signal_description"),
                    "channel": record.get("bridge_channel")
                },
                "related_methods": [
                    r for r in record.get("related_methods", [])
                    if r.get("name")  # Filter out nulls
                ]
            })
        
        logger.info(f"Found {len(traces)} semantic signal traces for {len(method_names)} methods")
        return traces
        
    except Exception as e:
        logger.error(f"Failed to get semantic signal trace: {e}")
        return []


async def get_cross_platform_trace(
    driver: Neo4jDriver, method_name: str, channel: Optional[str] = None, project_tags: Optional[list[str]] = None
) -> dict[str, Any]:
    """
    Get full visual trace from Flutter method to Native handler.

    Uses Deep Search: tries direct CALLS_BRIDGE first, then variable-length
    CALLS chain (1..3 hops) so wrapper layers (e.g. OHCameraManager,
    DeviceRepository) are found when the feature method calls through them.

    Paths traced:
    - Direct: Flutter Method → CALLS_BRIDGE → BridgeKey → HANDLED_BY → Native Method
    - Deep:   Flutter Method → CALLS*1..3 → (wrapper Method) → CALLS_BRIDGE → BridgeKey → HANDLED_BY → Native

    Args:
        driver: Neo4j driver instance.
        method_name: The Flutter method name to trace.
        channel: Optional channel filter (if multiple channels exist).
        project_tags: Optional list of project tags for @mentions filtering.

    Returns:
        Dictionary with nodes, edges, and file paths for visualization.
    """
    # 1. Try direct path first (Method -[:CALLS_BRIDGE]-> BridgeKey)
    result = await _get_cross_platform_trace_direct(
        driver, method_name, channel=channel, project_tags=project_tags
    )
    if result.get("found"):
        return result

    # 2. Deep Search: variable-length CALLS chain (wrapper layers)
    result = await _get_cross_platform_trace_deep(
        driver, method_name, channel=channel, project_tags=project_tags
    )
    if result.get("found"):
        logger.info(f"Deep trace found for '{method_name}' (via wrapper chain)")
        return result

    # 3. Partial trace: Flutter -> BridgeKey only (no native code ingested yet)
    result = await _get_cross_platform_trace_partial(
        driver, method_name, channel=channel, project_tags=project_tags
    )
    if result.get("found"):
        logger.info(f"Partial trace found for '{method_name}' (Flutter -> BridgeKey; no HANDLED_BY)")
        return result

    logger.warning(f"No trace found for method: {method_name}")
    return {
        "found": False,
        "method_name": method_name,
        "message": "No cross-platform trace found for this method",
    }


async def _get_cross_platform_trace_direct(
    driver: Neo4jDriver,
    method_name: str,
    channel: Optional[str] = None,
    project_tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    """
    Direct path: (Method)-[:CALLS_BRIDGE]->(BridgeKey)-[:HANDLED_BY]->(Native).
    """
    channel_filter = "AND b.channel = $channel" if channel else ""
    project_filter = "AND ($project_tags IS NULL OR flutter.project_tag IN $project_tags)" if project_tags else ""

    query = f"""
    MATCH path = (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)
                -[:HANDLED_BY]->(native:Method)
    WHERE flutter.name = $method_name {channel_filter} {project_filter}

    OPTIONAL MATCH (flutter)-[:IN_FILE|CONTAINS*]-(f1:File)
    OPTIONAL MATCH (native)-[:IN_FILE|CONTAINS*]-(f2:File)

    RETURN
        nodes(path) as nodes,
        relationships(path) as edges,
        f1.path as flutter_file,
        f2.path as native_file,
        b.channel as channel,
        b.name as bridge_method
    LIMIT 1
    """
    params = {"method_name": method_name, "project_tags": project_tags}
    if channel:
        params["channel"] = channel

    try:
        result = await driver.execute_query(query, params)
        if not result:
            return {"found": False}

        trace = result[0]
        return {
            "found": True,
            "method_name": method_name,
            "channel": trace.get("channel"),
            "bridge_method": trace.get("bridge_method"),
            "nodes": _format_nodes(trace.get("nodes", [])),
            "edges": _format_edges(trace.get("edges", [])),
            "files": {
                "flutter": trace.get("flutter_file"),
                "native": trace.get("native_file"),
            },
            "has_native": True,
            "visualization_url": "neo4j://localhost:7474",
        }
    except Exception as e:
        logger.error(f"Direct cross-platform trace failed: {e}")
        return {"found": False}


async def _get_cross_platform_trace_partial(
    driver: Neo4jDriver,
    method_name: str,
    channel: Optional[str] = None,
    project_tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    """
    Partial path: (Method)-[:CALLS_BRIDGE]->(BridgeKey) only.
    Used when native code has not been ingested (no HANDLED_BY relationships).
    """
    channel_filter = "AND b.channel = $channel" if channel else ""
    project_filter = "AND ($project_tags IS NULL OR flutter.project_tag IN $project_tags)" if project_tags else ""

    query = f"""
    MATCH path = (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)
    WHERE flutter.name = $method_name {channel_filter} {project_filter}

    OPTIONAL MATCH (flutter)-[:IN_FILE|CONTAINS*]-(f1:File)

    RETURN
        nodes(path) AS nodes,
        relationships(path) AS edges,
        f1.path AS flutter_file,
        b.channel AS channel,
        b.name AS bridge_method
    LIMIT 1
    """
    params: dict[str, Any] = {"method_name": method_name, "project_tags": project_tags}
    if channel:
        params["channel"] = channel

    try:
        result = await driver.execute_query(query, params)
        if not result:
            return {"found": False}

        trace = result[0]
        return {
            "found": True,
            "method_name": method_name,
            "channel": trace.get("channel"),
            "bridge_method": trace.get("bridge_method"),
            "nodes": _format_nodes(trace.get("nodes", [])),
            "edges": _format_edges(trace.get("edges", [])),
            "files": {
                "flutter": trace.get("flutter_file"),
                "native": None,
            },
            "has_native": False,
            "visualization_url": "neo4j://localhost:7474",
        }
    except Exception as e:
        logger.error(f"Partial cross-platform trace failed: {e}")
        return {"found": False}


async def _get_cross_platform_trace_deep(
    driver: Neo4jDriver,
    method_name: str,
    channel: Optional[str] = None,
    project_tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    """
    Deep path: (Method)-[:CALLS*1..3]->(wrapper Method)-[:CALLS_BRIDGE]->(BridgeKey)-[:HANDLED_BY]->(Native).

    Finds cross-platform impact when the feature method calls through wrapper layers
    (e.g. getSdCardFormatState → DeviceRepository → MethodChannel).
    """
    channel_filter = "AND b.channel = $channel" if channel else ""
    project_filter = "AND ($project_tags IS NULL OR flutter.project_tag IN $project_tags)" if project_tags else ""

    query = f"""
    MATCH (flutter:Method) WHERE flutter.name = $method_name {project_filter}

    MATCH (flutter)-[:CALLS*1..3]->(wrapper:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)
              -[:HANDLED_BY]->(native:Method)
    WHERE 1=1 {channel_filter}

    OPTIONAL MATCH (flutter)-[:IN_FILE|CONTAINS*]-(f1:File)
    OPTIONAL MATCH (native)-[:IN_FILE|CONTAINS*]-(f2:File)

    RETURN
        flutter,
        wrapper,
        b,
        native,
        f1.path as flutter_file,
        f2.path as native_file,
        b.channel as channel,
        b.name as bridge_method
    LIMIT 1
    """
    params = {"method_name": method_name, "project_tags": project_tags}
    if channel:
        params["channel"] = channel

    try:
        result = await driver.execute_query(query, params)
        if not result:
            return {"found": False}

        trace = result[0]
        # Build minimal path-like structures for compatibility (Neo4j driver may return Node or dict)
        nodes = [
            trace.get("flutter"),
            trace.get("wrapper"),
            trace.get("b"),
            trace.get("native"),
        ]
        try:
            formatted_nodes = _format_nodes([n for n in nodes if n is not None])
        except Exception as fmt_err:
            logger.debug("Deep trace node formatting fallback: %s", fmt_err)
            formatted_nodes = []

        return {
            "found": True,
            "method_name": method_name,
            "channel": trace.get("channel"),
            "bridge_method": trace.get("bridge_method"),
            "nodes": formatted_nodes,
            "edges": [],  # Deep path edges not formatted for now
            "files": {
                "flutter": trace.get("flutter_file"),
                "native": trace.get("native_file"),
            },
            "has_native": True,
            "visualization_url": "neo4j://localhost:7474",
        }
    except Exception as e:
        logger.error(f"Deep cross-platform trace failed: {e}")
        return {"found": False}


async def detect_ghost_bridges(driver: Neo4jDriver) -> list[dict[str, Any]]:
    """
    Detect "Ghost Bridges" - MethodChannel calls with no Native handler.

    Smart filter: if the graph has no Android/iOS nodes, returns [] (feature disabled).
    Also filters out blacklisted channel names (indirect, api, http, dio).

    Returns:
        List of ghost bridges with details about the orphaned calls.
    """
    if not await has_native_nodes(driver):
        logger.info("Ghost bridge detection disabled: no Android/iOS code in graph")
        return []

    query = """
    // Find BridgeKey nodes that are CALLED but not HANDLED
    MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)
    WHERE NOT EXISTS {
        MATCH (b)-[:HANDLED_BY]->(:Method)
    }

    // Get the Flutter file and method details
    OPTIONAL MATCH (flutter_file:File)-[:CONTAINS]->(flutter)

    RETURN 
        b.name as bridge_method,
        b.channel as channel,
        flutter.name as flutter_method,
        flutter_file.path as flutter_file,
        flutter.line as line,
        COUNT(*) as call_count
    ORDER BY call_count DESC
    """

    try:
        result = await driver.execute_query(query, {})

        raw = [
            {
                "bridge_method": record["bridge_method"],
                "channel": record["channel"],
                "flutter_method": record["flutter_method"],
                "flutter_file": record["flutter_file"],
                "line": record["line"],
                "call_count": record["call_count"],
                "severity": "HIGH",
                "message": (
                    f"Bridge call '{record['bridge_method']}' on channel "
                    f"'{record['channel']}' has no Native handler. "
                    f"This will result in method.notImplemented() at runtime."
                ),
            }
            for record in result
        ]
        ghost_bridges = [g for g in raw if not _is_channel_blacklisted(g.get("channel"))]
        logger.info(f"Detected {len(ghost_bridges)} ghost bridges (after blacklist filter)")
        return ghost_bridges

    except Exception as e:
        logger.error(f"Failed to detect ghost bridges: {e}")
        raise


async def detect_ghost_bridges_in_files(
    driver: Neo4jDriver, file_paths: list[str]
) -> list[dict[str, Any]]:
    """
    Detect ghost bridges only in the given files (e.g. MR changed files).

    Smart filter: if the graph has no Android/iOS nodes, returns [].
    Blacklisted channels (indirect, api, http, dio) are excluded.

    Args:
        driver: Neo4j driver instance.
        file_paths: List of file paths to restrict to (e.g. from diff_analysis).

    Returns:
        List of ghost bridges whose flutter_file is in file_paths.
    """
    if not file_paths:
        return []
    if not await has_native_nodes(driver):
        logger.info("Ghost bridge detection disabled: no Android/iOS code in graph")
        return []

    query = """
    MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)
    WHERE NOT EXISTS {
        MATCH (b)-[:HANDLED_BY]->(:Method)
    }
    OPTIONAL MATCH (flutter_file:File)-[:CONTAINS]->(flutter)
    RETURN
        b.name as bridge_method,
        b.channel as channel,
        flutter.name as flutter_method,
        flutter_file.path as flutter_file,
        flutter.line as line,
        1 as call_count
    ORDER BY flutter_file.path, flutter.line
    """
    try:
        result = await driver.execute_query(query, {})
        allowed = set((f or "").replace("\\", "/").strip() for f in file_paths if f)
        allowed_basenames = set(f.split("/")[-1] for f in allowed if "/" in f)

        def path_matches(p: str) -> bool:
            if not p:
                return False
            if p in allowed:
                return True
            if p.split("/")[-1] in allowed_basenames:
                return True
            return any(p.endswith("/" + a) for a in allowed)

        ghost_bridges = []
        seen = set()
        for record in result:
            path = (record.get("flutter_file") or "").replace("\\", "/")
            if not path or not path_matches(path):
                continue
            if _is_channel_blacklisted(record.get("channel")):
                continue
            key = (record["bridge_method"], record["channel"], path, record.get("line"))
            if key in seen:
                continue
            seen.add(key)
            ghost_bridges.append({
                "bridge_method": record["bridge_method"],
                "channel": record["channel"],
                "flutter_method": record["flutter_method"],
                "flutter_file": path,
                "line": record["line"],
                "call_count": 1,
                "severity": "HIGH",
                "message": (
                    f"Bridge call '{record['bridge_method']}' on channel "
                    f"'{record['channel']}' has no Native handler. "
                    f"This will result in method.notImplemented() at runtime."
                ),
            })
        logger.info(f"Detected {len(ghost_bridges)} relevant ghost bridges (in MR files, after blacklist)")
        return ghost_bridges
    except Exception as e:
        logger.error(f"Failed to detect ghost bridges in files: {e}")
        raise


async def find_orphaned_handlers(driver: Neo4jDriver) -> list[dict[str, Any]]:
    """
    Find "Orphaned Handlers" - Native handlers with no Flutter calls.

    The reverse of ghost bridges: Native code that's never called from Flutter.
    This indicates dead code that can potentially be removed.

    Returns:
        List of orphaned handlers.
    """
    query = """
    // Find BridgeKey nodes that are HANDLED but not CALLED
    MATCH (b:BridgeKey)-[:HANDLED_BY]->(native:Method)
    WHERE NOT EXISTS {
        MATCH (:Method)-[:CALLS_BRIDGE]->(b)
    }

    // Get the Native file details
    OPTIONAL MATCH (native_file:File)-[:CONTAINS]->(native)

    RETURN 
        b.name as bridge_method,
        b.channel as channel,
        native.name as native_method,
        native_file.path as native_file,
        native.line as line
    """

    try:
        result = await driver.execute_query(query, {})

        orphaned_handlers = [
            {
                "bridge_method": record["bridge_method"],
                "channel": record["channel"],
                "native_method": record["native_method"],
                "native_file": record["native_file"],
                "line": record["line"],
                "severity": "MEDIUM",  # Orphaned handlers are less critical
                "message": (
                    f"Native handler for '{record['bridge_method']}' "
                    f"is never called from Flutter. Consider removing dead code."
                ),
            }
            for record in result
        ]

        logger.info(f"Found {len(orphaned_handlers)} orphaned handlers")
        return orphaned_handlers

    except Exception as e:
        logger.error(f"Failed to find orphaned handlers: {e}")
        raise


async def get_impact_analysis(
    driver: Neo4jDriver, changed_files: list[str]
) -> dict[str, Any]:
    """
    Analyze the impact of changes to specific files.

    Given a list of changed files (e.g., from a Merge Request diff),
    this query identifies all downstream dependencies and potential
    affected areas in the cross-platform codebase.

    Args:
        driver: Neo4j driver instance.
        changed_files: List of file paths that were modified.

    Returns:
        Impact analysis report with affected methods and dependencies.
    """
    query = """
    // Find all methods in changed files
    MATCH (changed_file:File)-[:CONTAINS]->(changed_method:Method)
    WHERE changed_file.path IN $changed_files

    // Find all bridge calls from these methods
    OPTIONAL MATCH (changed_method)-[:CALLS_BRIDGE]->(b:BridgeKey)
                  -[:HANDLED_BY]->(affected_native:Method)
    OPTIONAL MATCH (native_file:File)-[:CONTAINS]->(affected_native)

    // Also find reverse impact: if a changed method is a handler
    OPTIONAL MATCH (upstream_bridge:BridgeKey)-[:HANDLED_BY]->(changed_method)
    OPTIONAL MATCH (upstream_flutter:Method)-[:CALLS_BRIDGE]->(upstream_bridge)
    OPTIONAL MATCH (upstream_file:File)-[:CONTAINS]->(upstream_flutter)

    RETURN 
        changed_file.path as changed_file,
        changed_method.name as changed_method,
        COLLECT(DISTINCT {
            type: 'downstream',
            bridge: b.name,
            channel: b.channel,
            affected_method: affected_native.name,
            affected_file: native_file.path
        }) as downstream_impact,
        COLLECT(DISTINCT {
            type: 'upstream',
            bridge: upstream_bridge.name,
            channel: upstream_bridge.channel,
            caller_method: upstream_flutter.name,
            caller_file: upstream_file.path
        }) as upstream_impact
    """

    try:
        result = await driver.execute_query(query, {"changed_files": changed_files})

        # Format impact analysis
        impact_report = {
            "changed_files": changed_files,
            "total_affected_methods": len(result),
            "downstream_impacts": [],
            "upstream_impacts": [],
        }

        for record in result:
            # Filter out null/empty impacts
            downstream = [
                d for d in record.get("downstream_impact", []) if d.get("bridge")
            ]
            upstream = [
                u for u in record.get("upstream_impact", []) if u.get("bridge")
            ]

            if downstream:
                impact_report["downstream_impacts"].extend(downstream)
            if upstream:
                impact_report["upstream_impacts"].extend(upstream)

        logger.info(
            f"Impact analysis: {len(impact_report['downstream_impacts'])} downstream, "
            f"{len(impact_report['upstream_impacts'])} upstream impacts"
        )

        return impact_report

    except Exception as e:
        logger.error(f"Failed to perform impact analysis: {e}")
        raise


async def get_bridge_statistics(driver: Neo4jDriver) -> dict[str, Any]:
    """
    Get overall statistics about bridge usage in the codebase.

    Useful for dashboards and health metrics.

    Returns:
        Statistics about bridge usage, coverage, and potential issues.
    """
    query = """
    // Count total bridge keys
    MATCH (b:BridgeKey)
    WITH COUNT(b) as total_bridges

    // Count bridges with handlers
    MATCH (b_handled:BridgeKey)-[:HANDLED_BY]->(:Method)
    WITH total_bridges, COUNT(DISTINCT b_handled) as handled_bridges

    // Count bridges with callers
    MATCH (:Method)-[:CALLS_BRIDGE]->(b_called:BridgeKey)
    WITH total_bridges, handled_bridges, COUNT(DISTINCT b_called) as called_bridges

    // Count ghost bridges
    MATCH (flutter:Method)-[:CALLS_BRIDGE]->(ghost:BridgeKey)
    WHERE NOT EXISTS {
        MATCH (ghost)-[:HANDLED_BY]->(:Method)
    }
    WITH total_bridges, handled_bridges, called_bridges, COUNT(DISTINCT ghost) as ghost_count

    RETURN 
        total_bridges,
        handled_bridges,
        called_bridges,
        ghost_count,
        (handled_bridges * 100.0 / total_bridges) as coverage_percentage
    """

    try:
        result = await driver.execute_query(query, {})

        if result:
            stats = result[0]
            return {
                "total_bridges": stats.get("total_bridges", 0),
                "handled_bridges": stats.get("handled_bridges", 0),
                "called_bridges": stats.get("called_bridges", 0),
                "ghost_bridges": stats.get("ghost_count", 0),
                "coverage_percentage": round(
                    stats.get("coverage_percentage", 0), 2
                ),
                "health_status": (
                    "HEALTHY"
                    if stats.get("ghost_count", 0) == 0
                    else "AT_RISK" if stats.get("ghost_count", 0) < 5 else "CRITICAL"
                ),
            }
        else:
            return {
                "total_bridges": 0,
                "handled_bridges": 0,
                "called_bridges": 0,
                "ghost_bridges": 0,
                "coverage_percentage": 0,
                "health_status": "UNKNOWN",
            }

    except Exception as e:
        logger.error(f"Failed to get bridge statistics: {e}")
        raise


async def get_traceable_methods(
    driver: Neo4jDriver,
    limit: int = 100,
    project_tags: Optional[list[str]] = None,
) -> list[dict[str, Any]]:
    """
    List Flutter method names that have a cross-platform trace (full or partial).

    Full trace: Method -> BridgeKey -> Native handler (HANDLED_BY exists).
    Partial trace: Method -> BridgeKey only (no native code ingested yet).
    Returns both so the Graph UI can show methods and visualize partial trace.

    Args:
        driver: Neo4j driver instance.
        limit: Max number of (method_name, channel) pairs to return.
        project_tags: Optional list of project_tag to filter (e.g. from @mentions).

    Returns:
        List of {"method_name": str, "channel": str}.
    """
    project_filter = "AND ($project_tags IS NULL OR flutter.project_tag IN $project_tags)"
    # Include any Method that CALLS_BRIDGE (full trace has HANDLED_BY; partial is Flutter->BridgeKey only)
    query = f"""
    MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b:BridgeKey)
    WHERE 1=1 {project_filter}
    RETURN DISTINCT flutter.name AS method_name, b.channel AS channel
    ORDER BY method_name, channel
    LIMIT $limit
    """
    params: dict[str, Any] = {"limit": limit, "project_tags": project_tags}
    try:
        result = await driver.execute_query(query, params)
        out = []
        for record in result or []:
            mn = record.get("method_name")
            ch = record.get("channel")
            if mn:
                out.append({"method_name": mn, "channel": ch or ""})
        logger.info("Traceable methods: %d found (limit=%d)", len(out), limit)
        return out
    except Exception as e:
        logger.error("Failed to get traceable methods: %s", e)
        raise


async def get_files_for_bridge_or_signal(
    driver: Neo4jDriver,
    method_names: Optional[list[str]] = None,
    bridge_keys: Optional[list[str]] = None,
    project_tags: Optional[list[str]] = None,
) -> list[str]:
    """
    Get all file paths related to a bridge method or signal.

    Traverses graph relationships to find every file involved in the
    cross-platform flow:
    - Flutter files: Method -[:CALLS_BRIDGE]-> BridgeKey
    - Native files: BridgeKey -[:HANDLED_BY]-> Method
    - Deep chain: Method -[:CALLS*1..3]-> wrapper -[:CALLS_BRIDGE]-> BridgeKey
    - Signal-based: Method -[:TRIGGERS]-> Signal <-[:TRIGGERS]- OtherMethod

    Args:
        driver: Neo4j driver instance.
        method_names: Method names to search for (e.g. ['setWifiChange']).
        bridge_keys: Bridge key names to search for (e.g. ['SET_WIFI_CHANGE']).
        project_tags: Optional project tag filter.

    Returns:
        Deduplicated list of file_path strings.
    """
    if not method_names and not bridge_keys:
        return []

    project_filter = (
        "AND ($project_tags IS NULL OR m.project_tag IN $project_tags)"
        if project_tags else ""
    )

    # Query 1: Files from method_names via bridge calls + handlers
    query_by_methods = f"""
    // Find methods by name
    MATCH (m:Method)
    WHERE m.name IN $method_names {project_filter}

    // File containing the method
    OPTIONAL MATCH (f1:File)-[:CONTAINS]->(m)

    // Direct bridge calls from this method
    OPTIONAL MATCH (m)-[:CALLS_BRIDGE]->(b:BridgeKey)
    OPTIONAL MATCH (bf:File)-[:CONTAINS]->(m) WHERE (m)-[:CALLS_BRIDGE]->(b)

    // Native handlers for the bridge
    OPTIONAL MATCH (b)-[:HANDLED_BY]->(native:Method)
    OPTIONAL MATCH (nf:File)-[:CONTAINS]->(native)

    // Deep chain: wrapper methods
    OPTIONAL MATCH (m)-[:CALLS*1..3]->(wrapper:Method)-[:CALLS_BRIDGE]->(b2:BridgeKey)
    OPTIONAL MATCH (wf:File)-[:CONTAINS]->(wrapper)
    OPTIONAL MATCH (b2)-[:HANDLED_BY]->(native2:Method)
    OPTIONAL MATCH (nf2:File)-[:CONTAINS]->(native2)

    // Signal-based connections
    OPTIONAL MATCH (m)-[:TRIGGERS]->(s:Signal)<-[:TRIGGERS]-(sm:Method)
    OPTIONAL MATCH (sf:File)-[:CONTAINS]->(sm)

    WITH COLLECT(DISTINCT f1.path) + COLLECT(DISTINCT bf.path) +
         COLLECT(DISTINCT nf.path) + COLLECT(DISTINCT wf.path) +
         COLLECT(DISTINCT nf2.path) + COLLECT(DISTINCT sf.path) AS all_paths

    UNWIND all_paths AS p
    WITH p WHERE p IS NOT NULL
    RETURN COLLECT(DISTINCT p) AS file_paths
    """

    # Query 2: Files from bridge_keys
    query_by_bridge = """
    MATCH (b:BridgeKey)
    WHERE b.name IN $bridge_keys

    // Flutter callers
    OPTIONAL MATCH (flutter:Method)-[:CALLS_BRIDGE]->(b)
    OPTIONAL MATCH (ff:File)-[:CONTAINS]->(flutter)

    // Native handlers
    OPTIONAL MATCH (b)-[:HANDLED_BY]->(native:Method)
    OPTIONAL MATCH (nf:File)-[:CONTAINS]->(native)

    WITH COLLECT(DISTINCT ff.path) + COLLECT(DISTINCT nf.path) AS all_paths

    UNWIND all_paths AS p
    WITH p WHERE p IS NOT NULL
    RETURN COLLECT(DISTINCT p) AS file_paths
    """

    all_file_paths: set[str] = set()

    try:
        # Execute method-based query
        if method_names:
            result = await driver.execute_query(
                query_by_methods,
                {"method_names": method_names, "project_tags": project_tags},
            )
            for record in result:
                paths = record.get("file_paths", [])
                all_file_paths.update(p for p in paths if p)

        # Execute bridge-key-based query
        if bridge_keys:
            result = await driver.execute_query(
                query_by_bridge,
                {"bridge_keys": bridge_keys},
            )
            for record in result:
                paths = record.get("file_paths", [])
                all_file_paths.update(p for p in paths if p)

        logger.info(
            "get_files_for_bridge_or_signal: found %d unique files "
            "(methods=%s, bridges=%s)",
            len(all_file_paths),
            method_names,
            bridge_keys,
        )
        return sorted(all_file_paths)

    except Exception as e:
        logger.error("Failed to get files for bridge/signal: %s", e)
        return []


# ================================
# Helper Functions
# ================================



def _format_nodes(nodes: list) -> list[dict[str, Any]]:
    """
    Format Neo4j nodes for visualization.

    Handles both driver styles: _properties (internal) or .get() for properties.

    Args:
        nodes: List of Neo4j node objects.

    Returns:
        List of formatted node dictionaries.
    """
    formatted = []
    for node in nodes:
        if node is None:
            continue
        if isinstance(node, dict):
            formatted.append(node)
            continue
        if not hasattr(node, "labels"):
            continue
        try:
            props = getattr(node, "_properties", None) or getattr(node, "properties", None)
            if props is None and hasattr(node, "keys"):
                try:
                    props = {k: node[k] for k in node.keys()}
                except Exception:
                    props = {}
            if props is None:
                props = {}
            formatted.append(
                {
                    "id": getattr(node, "element_id", id(node)),
                    "labels": list(node.labels),
                    "properties": dict(props),
                }
            )
        except Exception as e:
            logger.debug("Skip formatting node %s: %s", type(node).__name__, e)
    return formatted


def _format_edges(edges: list) -> list[dict[str, Any]]:
    """
    Format Neo4j relationships for visualization.

    Args:
        edges: List of Neo4j relationship objects.

    Returns:
        List of formatted edge dictionaries.
    """
    formatted = []
    for edge in edges:
        # Extract properties from Neo4j relationship
        if hasattr(edge, "type") and hasattr(edge, "_properties"):
            formatted.append(
                {
                    "id": edge.element_id,
                    "type": edge.type,
                    "start_node": edge.start_node.element_id,
                    "end_node": edge.end_node.element_id,
                    "properties": dict(edge._properties),
                }
            )
        elif isinstance(edge, dict):
            formatted.append(edge)

    return formatted


# ================================
# Graph Validation Queries
# ================================


async def check_class_property_exists(
    driver: Neo4jDriver, class_name: str, property_name: str
) -> bool:
    """
    Check if a class has a HAS_PROPERTY relationship with a property.
    
    Used for validating OHText.abc references against graph.
    
    Args:
        driver: Neo4j driver instance.
        class_name: Name of the class (e.g., "OHText", "AppTexts").
        property_name: Name of the property.
        
    Returns:
        True if property exists, False otherwise.
    """
    query = """
    MATCH (c:Class {name: $class_name})-[:HAS_PROPERTY]->(p:Property {name: $property_name})
    RETURN count(c) as count
    """
    
    try:
        result = await driver.execute_query(
            query, {"class_name": class_name, "property_name": property_name}
        )
        if result and result[0].get("count", 0) > 0:
            return True
    except Exception as e:
        logger.debug(f"Property check query failed: {e}")
    
    # Fallback: Check if property exists as a constant/enum value
    fallback_query = """
    MATCH (c:Class {name: $class_name})
    OPTIONAL MATCH (c)-[:HAS_PROPERTY|DEFINES]->(p)
    WHERE p.name = $property_name OR p.name CONTAINS $property_name
    RETURN count(p) as count
    """
    
    try:
        result = await driver.execute_query(
            fallback_query,
            {"class_name": class_name, "property_name": property_name},
        )
        if result and result[0].get("count", 0) > 0:
            return True
    except Exception as e:
        logger.debug(f"Fallback property check failed: {e}")
    
    return False


async def check_architectural_violations(
    driver: Neo4jDriver, file_path: str
) -> list[dict[str, Any]]:
    """
    Check for architectural violations in file dependencies.
    
    Rule: SERVICE nodes CANNOT have DEPENDS_ON edges to UI_WIDGET nodes.
    
    Args:
        driver: Neo4j driver instance.
        file_path: Path to the file to check.
        
    Returns:
        List of violation dictionaries with details.
    """
    query = """
    MATCH (f1:File {path: $file_path})
    MATCH (f1)-[:DEPENDS_ON]->(f2:File)
    WHERE f1.type = 'SERVICE' AND f2.type = 'UI_WIDGET'
    RETURN f2.path as violated_file, f2.type as violated_type
    """
    
    try:
        result = await driver.execute_query(query, {"file_path": file_path})
        violations = []
        for record in result:
            violations.append({
                "violated_file": record.get("violated_file"),
                "violated_type": record.get("violated_type"),
            })
        return violations
    except Exception as e:
        logger.error(f"Architectural violation check failed: {e}")
        return []


async def get_function_callers(
    driver: Neo4jDriver, function_name: str, limit: int = 20
) -> list[dict[str, Any]]:
    """
    Find all methods that CALL a specific function.
    
    Used for regression impact analysis - shows which code will be affected
    by changes to a function.
    
    Args:
        driver: Neo4j driver instance.
        function_name: Name of the function to find callers for.
        limit: Maximum number of callers to return.
        
    Returns:
        List of caller information dictionaries.
    """
    query = """
    MATCH (caller:Method)-[:CALLS]->(target:Method {name: $function_name})
    OPTIONAL MATCH (caller_file:File)-[:CONTAINS]->(caller)
    RETURN caller.name as caller_name,
           caller_file.path as caller_file,
           caller.line as caller_line,
           caller.signature as caller_signature
    LIMIT $limit
    """
    
    try:
        result = await driver.execute_query(
            query, {"function_name": function_name, "limit": limit}
        )
        callers = []
        for record in result:
            callers.append({
                "name": record.get("caller_name"),
                "file": record.get("caller_file"),
                "line": record.get("caller_line"),
                "signature": record.get("caller_signature"),
            })
        return callers
    except Exception as e:
        logger.error(f"Failed to find callers for {function_name}: {e}")
        return []


async def find_duplicate_functions(
    driver: Neo4jDriver, func_hash: str, func_name: str
) -> list[dict[str, Any]]:
    """
    Find duplicate functions using AST hash comparison.
    
    Args:
        driver: Neo4j driver instance.
        func_hash: SHA256 hash of normalized function AST.
        func_name: Function name.
        
    Returns:
        List of duplicate function information.
    """
    query = """
    MATCH (m:Method)
    WHERE m.ast_hash = $func_hash AND m.name <> $func_name
    OPTIONAL MATCH (f:File)-[:CONTAINS]->(m)
    RETURN m.name as name, f.path as file, m.line as line, m.ast_hash as hash
    LIMIT 5
    """
    
    try:
        result = await driver.execute_query(
            query, {"func_hash": func_hash, "func_name": func_name}
        )
        duplicates = []
        for record in result:
            duplicates.append({
                "name": record.get("name"),
                "file": record.get("file"),
                "line": record.get("line"),
                "similarity": ">90%",
            })
        return duplicates
    except Exception as e:
        logger.debug(f"Duplicate function query failed: {e}")
        return []
