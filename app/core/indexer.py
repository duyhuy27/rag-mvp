"""
Bridge Indexer Module.

Scans Flutter (.dart) and Kotlin (.kt) files for platform bridge method calls
and generates a registry JSON for targeted RAG retrieval.

Patterns detected:
- Dart: invokeMethod('METHOD_NAME')
- Kotlin: call.method == "METHOD_NAME", Constants.Command.METHOD_NAME
"""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set

logger = logging.getLogger(__name__)


@dataclass
class BridgePattern:
    """Represents a bridge method call mapping."""

    method_name: str
    dart_paths: List[str] = field(default_factory=list)
    kt_paths: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        """Convert to dictionary format for JSON serialization."""
        return {
            "dart_paths": sorted(set(self.dart_paths)),
            "kt_paths": sorted(set(self.kt_paths)),
        }


class BridgeIndexer:
    """
    Scans codebase for Flutter ↔ Native platform bridge method calls.

    Features:
    - Detects invokeMethod() calls in .dart files
    - Detects call.method and Constants.Command patterns in .kt files
    - Generates registry JSON for targeted RAG search
    """

    # Regex patterns
    DART_INVOKE_PATTERN = re.compile(
        r'invokeMethod\([\'"](\w+)[\'"]\)',
        re.MULTILINE | re.IGNORECASE,
    )

    KT_CALL_METHOD_PATTERN = re.compile(
        r'call\.method\s*==\s*[\'"](\w+)[\'"]',
        re.MULTILINE,
    )

    KT_CONSTANTS_PATTERN = re.compile(
        r'Constants\.Command\.(\w+)',
        re.MULTILINE,
    )

    def __init__(self, skip_dirs: Set[str] = None):
        """
        Initialize the BridgeIndexer.

        Args:
            skip_dirs: Directories to skip during scanning (e.g., build, node_modules).
        """
        self.skip_dirs = skip_dirs or {
            "build",
            "node_modules",
            ".gradle",
            ".dart_tool",
            ".idea",
            ".git",
            "Pods",
        }
        self.registry: Dict[str, BridgePattern] = {}

    def _should_skip(self, path: Path) -> bool:
        """Check if path should be skipped."""
        return any(skip_dir in path.parts for skip_dir in self.skip_dirs)

    def scan_dart_files(self, repo_path: Path) -> Dict[str, List[str]]:
        """
        Scan .dart files for invokeMethod() calls.

        Args:
            repo_path: Path to repository root.

        Returns:
            Dict mapping method names to file paths.
        """
        method_to_files: Dict[str, List[str]] = {}

        if not repo_path.exists():
            logger.warning("Dart repo path does not exist: %s", repo_path)
            return method_to_files

        dart_files = [
            f for f in repo_path.rglob("*.dart") if not self._should_skip(f)
        ]
        logger.info("Scanning %d .dart files in %s", len(dart_files), repo_path)

        for dart_file in dart_files:
            try:
                content = dart_file.read_text(encoding="utf-8", errors="ignore")
                matches = self.DART_INVOKE_PATTERN.findall(content)

                for method_name in matches:
                    if method_name not in method_to_files:
                        method_to_files[method_name] = []
                    # Store relative path for cleaner registry
                    relative_path = str(dart_file.relative_to(repo_path))
                    method_to_files[method_name].append(relative_path)

            except Exception as e:
                logger.debug("Failed to read %s: %s", dart_file, e)
                continue

        logger.info(
            "Found %d unique method names in Dart files", len(method_to_files)
        )
        return method_to_files

    def scan_kotlin_files(self, repo_path: Path) -> Dict[str, List[str]]:
        """
        Scan .kt files for call.method and Constants.Command patterns.

        Args:
            repo_path: Path to repository root.

        Returns:
            Dict mapping method names to file paths.
        """
        method_to_files: Dict[str, List[str]] = {}

        if not repo_path.exists():
            logger.warning("Kotlin repo path does not exist: %s", repo_path)
            return method_to_files

        kt_files = [f for f in repo_path.rglob("*.kt") if not self._should_skip(f)]
        logger.info("Scanning %d .kt files in %s", len(kt_files), repo_path)

        for kt_file in kt_files:
            try:
                content = kt_file.read_text(encoding="utf-8", errors="ignore")

                # Extract from call.method == "METHOD_NAME"
                call_matches = self.KT_CALL_METHOD_PATTERN.findall(content)

                # Extract from Constants.Command.METHOD_NAME
                const_matches = self.KT_CONSTANTS_PATTERN.findall(content)

                all_matches = set(call_matches + const_matches)

                for method_name in all_matches:
                    if method_name not in method_to_files:
                        method_to_files[method_name] = []
                    relative_path = str(kt_file.relative_to(repo_path))
                    method_to_files[method_name].append(relative_path)

            except Exception as e:
                logger.debug("Failed to read %s: %s", kt_file, e)
                continue

        logger.info(
            "Found %d unique method names in Kotlin files", len(method_to_files)
        )
        return method_to_files

    def build_registry(
        self, dart_repo_paths: List[Path], kt_repo_paths: List[Path]
    ) -> Dict[str, Dict]:
        """
        Build complete registry from multiple repositories.

        Args:
            dart_repo_paths: List of paths to Dart/Flutter repositories.
            kt_repo_paths: List of paths to Kotlin/Android repositories.

        Returns:
            Registry dict: {method_name: {dart_paths: [...], kt_paths: [...]}}
        """
        logger.info("Building bridge registry...")

        # Aggregate Dart findings
        dart_methods: Dict[str, Set[str]] = {}
        for repo_path in dart_repo_paths:
            logger.info("Scanning Dart repo: %s", repo_path)
            findings = self.scan_dart_files(repo_path)
            for method, paths in findings.items():
                if method not in dart_methods:
                    dart_methods[method] = set()
                # Prefix with repo name for uniqueness
                dart_methods[method].update(
                    f"{repo_path.name}/{p}" for p in paths
                )

        # Aggregate Kotlin findings
        kt_methods: Dict[str, Set[str]] = {}
        for repo_path in kt_repo_paths:
            logger.info("Scanning Kotlin repo: %s", repo_path)
            findings = self.scan_kotlin_files(repo_path)
            for method, paths in findings.items():
                if method not in kt_methods:
                    kt_methods[method] = set()
                kt_methods[method].update(f"{repo_path.name}/{p}" for p in paths)

        # Merge into BridgePattern objects
        all_methods = set(dart_methods.keys()) | set(kt_methods.keys())

        for method_name in all_methods:
            pattern = BridgePattern(
                method_name=method_name,
                dart_paths=list(dart_methods.get(method_name, [])),
                kt_paths=list(kt_methods.get(method_name, [])),
            )
            self.registry[method_name] = pattern

        logger.info(
            "Registry built with %d bridge methods (%d Dart-only, %d Kotlin-only, %d cross-platform)",
            len(self.registry),
            sum(1 for p in self.registry.values() if p.dart_paths and not p.kt_paths),
            sum(1 for p in self.registry.values() if p.kt_paths and not p.dart_paths),
            sum(1 for p in self.registry.values() if p.dart_paths and p.kt_paths),
        )

        return {name: pattern.to_dict() for name, pattern in self.registry.items()}

    def save_registry(self, output_path: Path = None) -> None:
        """
        Save registry to JSON file.

        Args:
            output_path: Path to output JSON file (default: data/bridge_registry.json).
        """
        if output_path is None:
            output_path = Path("data/bridge_registry.json")

        # Ensure parent directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        registry_dict = {
            name: pattern.to_dict() for name, pattern in self.registry.items()
        }

        with output_path.open("w", encoding="utf-8") as f:
            json.dump(registry_dict, f, indent=2, ensure_ascii=False)

        logger.info("Registry saved to %s (%d methods)", output_path, len(self.registry))

    @staticmethod
    def load_registry(registry_path: Path = None) -> Dict[str, Dict]:
        """
        Load registry from JSON file.

        Args:
            registry_path: Path to registry JSON (default: data/bridge_registry.json).

        Returns:
            Registry dictionary.
        """
        if registry_path is None:
            registry_path = Path("data/bridge_registry.json")

        if not registry_path.exists():
            logger.warning("Registry file not found: %s", registry_path)
            return {}

        with registry_path.open("r", encoding="utf-8") as f:
            registry = json.load(f)

        logger.info("Loaded registry with %d methods", len(registry))
        return registry


# CLI entry point
if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    if len(sys.argv) < 2:
        print("Usage: python -m app.core.indexer <repo_path1> [repo_path2] ...")
        print("Example: python -m app.core.indexer /path/to/flutter_module /path/to/native_sdk")
        sys.exit(1)

    repo_paths = [Path(p) for p in sys.argv[1:]]

    # Heuristic: Separate Dart and Kotlin repos
    dart_repos = [p for p in repo_paths if any(p.rglob("*.dart"))]
    kt_repos = [p for p in repo_paths if any(p.rglob("*.kt"))]

    if not dart_repos and not kt_repos:
        logger.error("No .dart or .kt files found in provided paths")
        sys.exit(1)

    indexer = BridgeIndexer()
    registry = indexer.build_registry(dart_repo_paths=dart_repos, kt_repo_paths=kt_repos)
    indexer.save_registry()

    print(f"\n✅ Bridge registry generated with {len(registry)} methods")
    print(f"📂 Saved to: data/bridge_registry.json")
