"""
Mention Parser Service.

Extracts @ProjectName mentions from user queries to enable project-scoped filtering.
"""

import logging
import re
from typing import List, Tuple

logger = logging.getLogger(__name__)


class MentionParser:
    """
    Parse @mentions from user queries for project-scoped search.
    
    Example:
        "@ProjectA explain WiFi" -> mentions: ["ProjectA"], cleaned_query: "explain WiFi"
        "@ProjectA @ProjectB auth" -> mentions: ["ProjectA", "ProjectB"], cleaned_query: "auth"
    """
    
    # Regex pattern to match @ProjectName (alphanumeric, underscores, hyphens)
    MENTION_PATTERN = re.compile(r"@([A-Za-z0-9_-]+)")
    
    @classmethod
    def extract_mentions(cls, query: str) -> List[str]:
        """
        Extract all @mentions from a query.
        
        Args:
            query: User query text.
            
        Returns:
            List of mentioned project names (without @ prefix).
        """
        mentions = cls.MENTION_PATTERN.findall(query)
        unique_mentions = list(dict.fromkeys(mentions))  # Preserve order, remove duplicates
        
        logger.debug(f"Extracted {len(unique_mentions)} mentions from query: {unique_mentions}")
        return unique_mentions
    
    @classmethod
    def remove_mentions(cls, query: str) -> str:
        """
        Remove all @mentions from query to get clean search text.
        
        Args:
            query: User query text.
            
        Returns:
            Query with @mentions removed.
        """
        cleaned = cls.MENTION_PATTERN.sub("", query)
        # Clean up extra whitespace
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        
        logger.debug(f"Cleaned query: '{query}' -> '{cleaned}'")
        return cleaned
    
    @classmethod
    def parse_query(cls, query: str) -> Tuple[List[str], str]:
        """
        Parse query to extract mentions and clean query text.
        
        Args:
            query: User query text.
            
        Returns:
            Tuple of (mentions, cleaned_query).
        """
        mentions = cls.extract_mentions(query)
        cleaned_query = cls.remove_mentions(query)
        
        logger.info(f"Parsed query: mentions={mentions}, cleaned='{cleaned_query}'")
        return mentions, cleaned_query


# Global instance for dependency injection
_mention_parser: MentionParser = MentionParser()


def get_mention_parser() -> MentionParser:
    """
    Get the global MentionParser instance.
    
    Returns:
        MentionParser instance.
    """
    return _mention_parser
