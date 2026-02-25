"""
Code Diff Analyzer Service.

Parses git diffs and extracts structured information about changes:
- Changed files with paths
- Added/removed/modified lines with line numbers
- Code blocks per file
- Change types (addition, deletion, modification)

This service enables precise code review with line-specific recommendations.
"""

import logging
import re
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class FileChange:
    """
    Represents changes to a single file.

    Attributes:
        file_path: Path to the changed file.
        change_type: Type of change ('added', 'modified', 'deleted').
        added_lines: List of (line_number, content) tuples for added lines.
        removed_lines: List of (line_number, content) tuples for removed lines.
        context_lines: List of (line_number, content) tuples for context lines.
        hunks: List of diff hunks (blocks of changes).
    """

    file_path: str
    change_type: str  # 'added', 'modified', 'deleted'
    added_lines: list[tuple[int, str]]
    removed_lines: list[tuple[int, str]]
    context_lines: list[tuple[int, str]]
    hunks: list[dict[str, Any]]


@dataclass
class DiffAnalysis:
    """
    Complete analysis of a git diff.

    Attributes:
        changed_files: List of FileChange objects.
        total_additions: Total number of lines added.
        total_deletions: Total number of lines removed.
        file_changes: Dictionary mapping file paths to FileChange objects.
    """

    changed_files: list[FileChange]
    total_additions: int
    total_deletions: int
    file_changes: dict[str, FileChange]


class DiffAnalyzer:
    """
    Analyzes git diffs and extracts structured change information.

    Parses unified diff format and extracts:
    - File paths and change types
    - Line numbers for additions/deletions
    - Code blocks grouped by file
    - Context for better understanding
    """

    # Pattern to match diff header: diff --git a/path b/path
    DIFF_HEADER_PATTERN = re.compile(
        r"^diff --git a/(.+?) b/(.+?)$", re.MULTILINE
    )

    # Pattern to match file mode changes
    MODE_PATTERN = re.compile(r"^(new file mode|deleted file mode|old mode|new mode)")

    # Pattern to match hunk header: @@ -start,count +start,count @@
    HUNK_HEADER_PATTERN = re.compile(
        r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"
    )

    def parse_diff(self, diff_text: str) -> DiffAnalysis:
        """
        Parse a git diff and extract structured change information.

        Args:
            diff_text: Raw git diff text.

        Returns:
            DiffAnalysis object with parsed changes.

        Raises:
            ValueError: If diff format is invalid.
        """
        if not diff_text or not diff_text.strip():
            logger.warning("Empty diff provided")
            return DiffAnalysis(
                changed_files=[],
                total_additions=0,
                total_deletions=0,
                file_changes={},
            )

        try:
            changed_files = []
            total_additions = 0
            total_deletions = 0
            file_changes = {}

            # Split diff into file sections
            file_sections = self._split_diff_into_files(diff_text)

            for section in file_sections:
                file_change = self._parse_file_section(section)
                if file_change:
                    changed_files.append(file_change)
                    file_changes[file_change.file_path] = file_change
                    total_additions += len(file_change.added_lines)
                    total_deletions += len(file_change.removed_lines)

            logger.info(
                f"Parsed diff: {len(changed_files)} files, "
                f"+{total_additions} -{total_deletions} lines"
            )

            return DiffAnalysis(
                changed_files=changed_files,
                total_additions=total_additions,
                total_deletions=total_deletions,
                file_changes=file_changes,
            )

        except Exception as e:
            logger.error(f"Failed to parse diff: {e}")
            raise ValueError(f"Invalid diff format: {e}") from e

    def _split_diff_into_files(self, diff_text: str) -> list[str]:
        """
        Split diff text into sections, one per file.

        Args:
            diff_text: Raw git diff text.

        Returns:
            List of file section strings.
        """
        sections = []
        current_section = []
        lines = diff_text.split("\n")

        for line in lines:
            if line.startswith("diff --git"):
                if current_section:
                    sections.append("\n".join(current_section))
                current_section = [line]
            else:
                current_section.append(line)

        if current_section:
            sections.append("\n".join(current_section))

        return sections

    def _parse_file_section(self, section: str) -> FileChange | None:
        """
        Parse a single file section from the diff.

        Args:
            section: Diff section for one file.

        Returns:
            FileChange object or None if parsing fails.
        """
        lines = section.split("\n")

        # Extract file path from diff header
        file_path = None
        change_type = "modified"

        for line in lines:
            if line.startswith("diff --git"):
                match = self.DIFF_HEADER_PATTERN.match(line)
                if match:
                    file_path = match.group(2)  # Use 'b' path (new file path)
            elif line.startswith("new file mode"):
                change_type = "added"
            elif line.startswith("deleted file mode"):
                change_type = "deleted"
                # For deleted files, use 'a' path
                match = self.DIFF_HEADER_PATTERN.match(
                    next((l for l in lines if l.startswith("diff --git")), "")
                )
                if match:
                    file_path = match.group(1)

        if not file_path:
            logger.warning("Could not extract file path from diff section")
            return None

        # Parse hunks
        hunks = []
        added_lines = []
        removed_lines = []
        context_lines = []

        current_hunk = None
        old_line_num = None
        new_line_num = None
        old_count = 0
        new_count = 0

        in_hunk = False

        for i, line in enumerate(lines):
            # Check for hunk header
            hunk_match = self.HUNK_HEADER_PATTERN.match(line)
            if hunk_match:
                if current_hunk:
                    hunks.append(current_hunk)

                old_start = int(hunk_match.group(1))
                old_count = int(hunk_match.group(2) or 0)
                new_start = int(hunk_match.group(3))
                new_count = int(hunk_match.group(4) or 0)

                old_line_num = old_start
                new_line_num = new_start

                current_hunk = {
                    "old_start": old_start,
                    "old_count": old_count,
                    "new_start": new_start,
                    "new_count": new_count,
                    "added": [],
                    "removed": [],
                    "context": [],
                }
                in_hunk = True
                continue

            if not in_hunk:
                continue

            # Parse hunk content
            if line.startswith("+"):
                if not line.startswith("+++"):
                    content = line[1:]  # Remove '+' prefix
                    added_lines.append((new_line_num, content))
                    if current_hunk:
                        current_hunk["added"].append((new_line_num, content))
                    new_line_num += 1
            elif line.startswith("-"):
                if not line.startswith("---"):
                    content = line[1:]  # Remove '-' prefix
                    removed_lines.append((old_line_num, content))
                    if current_hunk:
                        current_hunk["removed"].append((old_line_num, content))
                    old_line_num += 1
            elif line.startswith(" "):
                content = line[1:]  # Remove ' ' prefix
                context_lines.append((new_line_num, content))
                if current_hunk:
                    current_hunk["context"].append((new_line_num, content))
                old_line_num += 1
                new_line_num += 1

        # Add last hunk
        if current_hunk:
            hunks.append(current_hunk)

        return FileChange(
            file_path=file_path,
            change_type=change_type,
            added_lines=added_lines,
            removed_lines=removed_lines,
            context_lines=context_lines,
            hunks=hunks,
        )

    def get_file_changes_summary(self, analysis: DiffAnalysis) -> str:
        """
        Generate a human-readable summary of file changes.

        Args:
            analysis: DiffAnalysis object.

        Returns:
            Formatted summary string.
        """
        if not analysis.changed_files:
            return "No files changed."

        summary_lines = []
        for file_change in analysis.changed_files:
            status_icon = {
                "added": "➕",
                "modified": "✏️",
                "deleted": "🗑️",
            }.get(file_change.change_type, "📝")

            summary_lines.append(
                f"{status_icon} **{file_change.file_path}** ({file_change.change_type})"
            )
            summary_lines.append(
                f"  - Added: {len(file_change.added_lines)} lines"
            )
            summary_lines.append(
                f"  - Removed: {len(file_change.removed_lines)} lines"
            )

        return "\n".join(summary_lines)

    def get_changed_code_blocks(
        self, analysis: DiffAnalysis, file_path: str | None = None
    ) -> list[dict[str, Any]]:
        """
        Extract code blocks for changed files.

        Args:
            analysis: DiffAnalysis object.
            file_path: Optional file path filter.

        Returns:
            List of code block dictionaries with file path, line numbers, and content.
        """
        blocks = []

        for file_change in analysis.changed_files:
            if file_path and file_change.file_path != file_path:
                continue

            for hunk in file_change.hunks:
                block = {
                    "file_path": file_change.file_path,
                    "old_start": hunk["old_start"],
                    "new_start": hunk["new_start"],
                    "added_lines": [
                        {"line": line_num, "content": content}
                        for line_num, content in hunk["added"]
                    ],
                    "removed_lines": [
                        {"line": line_num, "content": content}
                        for line_num, content in hunk["removed"]
                    ],
                    "context_lines": [
                        {"line": line_num, "content": content}
                        for line_num, content in hunk["context"]
                    ],
                }
                blocks.append(block)

        return blocks
