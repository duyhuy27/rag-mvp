"""
Chunk Filtering Service Module.

Post-retrieval filtering to remove irrelevant code chunks
based on query context and domain analysis.
"""

import logging
from typing import Any, Dict, List, Set

logger = logging.getLogger(__name__)


class ChunkFilter:
    """
    Filter retrieved chunks based on query domain context.
    
    Prevents semantic confusion by removing chunks that match
    keywords but are from wrong domain (e.g., session mgmt vs WiFi config).
    Also filters out non-logic files (localization, assets, UI-only files).
    """
    
    # Patterns that indicate session management code
    SESSION_MGMT_PATTERNS = [
        "disconnectAllDevice",
        "destroy()",
        "session.remove",
        "cleanup",
        "lifecycle",
    ]
    
    # Patterns that indicate WiFi configuration code
    WIFI_CONFIG_PATTERNS = [
        "setWifi",
        "wifiChange",
        "ssid",
        "password",
        "keepConnect",
        "manual",
    ]
    
    # File path patterns to EXCLUDE (non-logic files)
    NON_LOGIC_FILE_PATTERNS = [
        # Localization files
        "/l10n/",
        "/localization/",
        "/i18n/",
        "_text.dart",  # e.g., vi_text.dart, en_text.dart
        "/strings/",
        "/translations/",
        
        # Asset files (with or without leading slash)
        "assets/images/",
        "assets/icons/",
        "assets/fonts/",
        "assets/strings/",
        
        # Generated files (often non-logic)
        ".g.dart",  # Generated files
        ".freezed.dart",
        
        # Pure UI files (optional - be careful with this)
        # Note: Commented out by default, uncomment if your project has pure UI widgets/views
        # "/widgets/",  # Only if widgets are pure UI without logic
        # "/views/",    # Only if views are pure presentation
    ]
    
    # Logic-containing directories (PRIORITY)
    LOGIC_FILE_PATTERNS = [
        "/controllers/",
        "/services/",
        "/providers/",
        "/models/",  # May contain business logic
        "/repositories/",
        "/blocs/",
        "/cubits/",
        # Native
        "/android/src/",
        "/ios/Classes/",
        "/ios/Source/",
    ]
    
    def is_non_logic_file(self, file_path: str) -> bool:
        """
        Check if file is a non-logic file (localization, assets, etc.).
        
        Args:
            file_path: File path to check
            
        Returns:
            True if file should be excluded (non-logic file)
        """
        file_path_lower = file_path.lower()
        
        # Check if file matches any non-logic pattern
        for pattern in self.NON_LOGIC_FILE_PATTERNS:
            if pattern.lower() in file_path_lower:
                return True
        
        return False
    
    def is_logic_file(self, file_path: str) -> bool:
        """
        Check if file is in a logic-containing directory.
        
        Args:
            file_path: File path to check
            
        Returns:
            True if file is likely to contain business logic
        """
        file_path_lower = file_path.lower()
        
        # Check if file is in a logic directory
        for pattern in self.LOGIC_FILE_PATTERNS:
            if pattern.lower() in file_path_lower:
                return True
        
        # Check file extensions for native files
        if file_path_lower.endswith(('.kt', '.swift', '.m', '.java')):
            return True
        
        return False
    
    def is_pure_session_mgmt(self, content: str) -> bool:
        """
        Check if chunk is purely about session lifecycle management.
        
        Args:
            content: Chunk content
            
        Returns:
            True if chunk is only session management (no domain logic)
        """
        content_lower = content.lower()
        
        # Has session patterns
        has_session = any(
            pattern.lower() in content_lower 
            for pattern in self.SESSION_MGMT_PATTERNS
        )
        
        # Does NOT have WiFi patterns
        no_wifi = not any(
            pattern.lower() in content_lower
            for pattern in self.WIFI_CONFIG_PATTERNS
        )
        
        return has_session and no_wifi
    
    def filter_chunks(
        self,
        chunks: List[Dict[str, Any]],
        domains: Set[str],
        should_filter_session: bool,
        enable_file_filtering: bool = True,
        boost_logic_files: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Filter chunks based on detected domains and file types.
        Also re-ranks chunks to prioritize logic-containing files.
        
        Args:
            chunks: Retrieved chunks with payload
            domains: Detected query domains
            should_filter_session: Whether to filter session mgmt code
            enable_file_filtering: Whether to filter non-logic files (default: True)
            boost_logic_files: Whether to boost scores of logic files (default: True)
            
        Returns:
            Filtered and re-ranked list of chunks
        """
        filtered = []
        removed_session = 0
        removed_non_logic = 0
        
        for chunk in chunks:
            payload = chunk.get("payload", {})
            content = payload.get("content", "")
            file_path = payload.get("file_path", "")
            
            # PHASE 1: Filter non-logic files (localization, assets, etc.)
            if enable_file_filtering and self.is_non_logic_file(file_path):
                logger.debug(
                    "Filtered out non-logic file: %s",
                    file_path
                )
                removed_non_logic += 1
                continue
            
            # PHASE 2: Filter session management (if enabled)
            if should_filter_session and self.is_pure_session_mgmt(content):
                logger.debug(
                    "Filtered out session mgmt chunk: %s",
                    file_path
                )
                removed_session += 1
                continue
            
            # PHASE 3: Boost logic files
            if boost_logic_files and self.is_logic_file(file_path):
                # Increase score by 10% for logic files
                original_score = chunk.get("score", 0.0)
                chunk["score"] = min(1.0, original_score * 1.15)  # 15% boost, capped at 1.0
                chunk["boosted"] = True
            
            filtered.append(chunk)
        
        # Re-sort by score after boosting
        if boost_logic_files:
            filtered.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        
        if removed_session > 0 or removed_non_logic > 0:
            logger.info(
                "Filtered %d/%d chunks (removed %d non-logic files, %d session mgmt)",
                removed_session + removed_non_logic,
                len(chunks),
                removed_non_logic,
                removed_session,
            )
        
        return filtered


# Global instance
_chunk_filter: ChunkFilter = None


def get_chunk_filter() -> ChunkFilter:
    """Get global ChunkFilter instance."""
    global _chunk_filter
    if _chunk_filter is None:
        _chunk_filter = ChunkFilter()
    return _chunk_filter
