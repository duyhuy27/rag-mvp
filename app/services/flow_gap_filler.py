"""
Flow Gap Filler Service.

Ensures all architectural layers are represented in retrieval results
for cross-platform flow queries (e.g. "luồng setWifiChange từ Flutter đến Native").

This module runs AFTER initial retrieval + chunk filtering to detect
missing layers and fill them via targeted file_path-based scroll queries.
"""

import logging
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)


async def ensure_flow_layers_in_results(
    vector_service: Any,
    flow_file_patterns: Dict[str, List[str]],
    current_results: List[Dict[str, Any]],
    project_tags: Optional[List[str]] = None,
    chunks_per_layer: int = 8,
    required_file_paths: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Gap-fill retrieval results to ensure all flow layers are represented.

    Compares current results' file_paths against required layer patterns.
    For any missing layer, performs a targeted scroll_by_file_path query
    and merges results (deduped).

    Args:
        vector_service: VectorService instance (must have scroll_by_file_path).
        flow_file_patterns: Dict mapping layer name -> list of file_path
            substring patterns (e.g. {"controller": ["wifi_list_controller"]}).
        current_results: Existing retrieval results to check and augment.
        project_tags: Optional project tag filter for scroll queries.
        chunks_per_layer: Max chunks to retrieve per missing layer.
        required_file_paths: Optional list of exact file paths from graph
            that MUST be present (graph-driven gap fill).

    Returns:
        Merged results with gap-filled chunks (deduped by id).
    """
    # Build set of current file_paths (lowercased for matching)
    existing_files: Set[str] = set()
    existing_ids: Set[str] = set()
    for result in current_results:
        payload = result.get("payload", {})
        fp = payload.get("file_path", "")
        if fp:
            existing_files.add(fp.lower())
        rid = result.get("id")
        if rid:
            existing_ids.add(str(rid))

    gap_fill_results: List[Dict[str, Any]] = []
    missing_layers: List[str] = []

    # Check each layer for presence in current results
    for layer_name, patterns in flow_file_patterns.items():
        layer_found = False
        for pattern in patterns:
            pattern_lower = pattern.lower()
            if any(pattern_lower in fp for fp in existing_files):
                layer_found = True
                break

        if not layer_found:
            missing_layers.append(layer_name)
            logger.info("Flow gap detected: layer '%s' missing (patterns: %s)", layer_name, patterns)

            # Retrieve chunks for each pattern in this layer
            for pattern in patterns:
                chunks = await vector_service.scroll_by_file_path(
                    file_path_pattern=pattern,
                    limit=chunks_per_layer,
                    project_tags=project_tags,
                )

                # Dedupe and add
                for chunk in chunks:
                    chunk_id = str(chunk.get("id", ""))
                    if chunk_id and chunk_id not in existing_ids:
                        chunk["gap_fill_layer"] = layer_name
                        gap_fill_results.append(chunk)
                        existing_ids.add(chunk_id)

    # Graph-driven gap fill: exact file paths from Neo4j
    if required_file_paths:
        for file_path in required_file_paths:
            file_path_lower = file_path.lower()

            # Skip if already present
            if any(file_path_lower in fp or fp in file_path_lower for fp in existing_files):
                continue

            logger.info("Graph gap-fill: file '%s' missing from results", file_path)

            # Try exact match first, then file basename
            basename = file_path.split("/")[-1]
            chunks = await vector_service.scroll_by_file_path(
                file_path_pattern=basename,
                limit=chunks_per_layer,
                project_tags=project_tags,
            )

            for chunk in chunks:
                chunk_id = str(chunk.get("id", ""))
                if chunk_id and chunk_id not in existing_ids:
                    chunk["gap_fill_layer"] = "graph_required"
                    gap_fill_results.append(chunk)
                    existing_ids.add(chunk_id)

    if gap_fill_results:
        logger.info(
            "Flow gap-fill complete: %d missing layers (%s), added %d chunks",
            len(missing_layers),
            ", ".join(missing_layers),
            len(gap_fill_results),
        )
    else:
        logger.debug("No flow gaps detected - all layers present")

    # Merge: original results first, gap-fill appended
    return current_results + gap_fill_results
