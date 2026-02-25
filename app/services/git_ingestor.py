"""
Git Ingestor Service Module.

Production-grade service for cloning GitHub repositories, processing code files
with language-aware chunking, and indexing them into the RAG vector store.

Features:
- Safe file reading with size limits and binary detection
- Mobile-first code splitting strategy (Flutter, Android, iOS)
- Deep Context Aware Dart/Flutter chunking
- Metadata enrichment for each chunk
- Automatic cleanup of temporary files
"""

import asyncio  # Phase 4: AST chunking timeout
import hashlib  # Phase 3.6: Clone path sanitization
import logging
import re  # Phase 3.8: Code Structure Extraction
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from scripts.local_git_analyzer import LocalGitAnalyzer

from app.core.activity_logger import ActivityLogger
from app.schemas.activity_log import ActivityAction, ActivityStatus
from app.schemas.repo_config import RepoConfig  # NEW: Phase 3.6

from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.project_service import ProjectService  # NEW: Phase 3.7.3
from app.services.vector_store import VectorService, get_vector_service
from app.services.ast_chunker import ASTChunker  # NEW: Phase 4 (Week 2)
from app.services.code_parser import CodeParser  # NEW: Phase 4 (Week 2)
from app.core.config import get_settings

# Configure module logger
logger = logging.getLogger(__name__)


# ==================================
# Configuration Constants
# ==================================

# Maximum file size to process (500KB) - prevents memory issues with large files
MAX_FILE_SIZE: int = 1024 * 500  # 500KB



# Base directory for cloned repos
TEMP_REPOS_DIR: str = "/tmp/repos"


# ==================================
# Deep Context Aware Dart Separators
# ==================================
# Custom separators optimized for Flutter/Dart code structure.
# Ordered from largest semantic units (classes) to smallest (characters).
# This ensures Widget Trees and Flutter components stay intact.

DART_SEPARATORS: List[str] = [
    # === Top-level declarations (largest units) ===
    "\nclass ",              # Class definition
    "\nabstract class ",     # Abstract class
    "\nmixin ",              # Mixin declaration
    "\nextension ",          # Extension declaration
    "\nenum ",               # Enum declaration
    "\ntypedef ",            # Type alias
    
    # === Flutter-specific patterns ===
    "\n  @override",         # Override methods (build, initState, etc.)
    "\n  Widget build(",     # Widget build method (CRITICAL for UI)
    "\n  State<",            # State class creation
    
    # === Common method patterns ===
    "\n  void ",             # Void methods
    "\n  Future<",           # Async Future methods
    "\n  Stream<",           # Stream methods
    "\n  static ",           # Static members
    "\n  final ",            # Final fields
    "\n  late ",             # Late initialization
    
    # === Testing patterns ===
    "\n  testWidgets(",      # Flutter widget tests
    "\n  test(",             # Unit tests
    "\n  group(",            # Test groups
    "\n  setUp(",            # Test setup
    "\n  tearDown(",         # Test teardown
    
    # === General code structure ===
    "\n\n",                  # Paragraph breaks
    "\n",                    # Line breaks
    " ",                     # Word boundaries
    "",                      # Character level (last resort)
]


# ==================================
# File Filtering Constants
# ==================================

# Directories to skip (common in mobile/web projects)
SKIP_DIRECTORIES: Set[str] = {
    # Package managers & dependencies
    "node_modules",
    ".dart_tool",
    ".pub-cache",
    "Pods",
    ".gradle",
    "build",
    "dist",
    # Virtual environments
    "venv",
    ".venv",
    "env",
    ".env",
    # Cache & compiled
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    # Version control
    ".git",
    ".svn",
    # IDE
    ".idea",
    ".vscode",
    # iOS/Android build artifacts
    "DerivedData",
    ".cxx",
    # Flutter
    ".flutter-plugins",
    ".flutter-plugins-dependencies",
}

# File patterns to skip
SKIP_FILE_EXTENSIONS: Set[str] = {
    # Lock files
    ".lock",
    ".lockb",
    # Logs
    ".log",
    # Compiled/Binary
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".o",
    ".a",
    ".class",
    ".jar",
    ".pyc",
    ".pyo",
    ".dex",
    # Archives
    ".zip",
    ".tar",
    ".gz",
    ".rar",
    ".7z",
    # Images
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".svg",
    ".webp",
    ".bmp",
    ".tiff",
    # Videos
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    # Audio
    ".mp3",
    ".wav",
    ".ogg",
    ".m4a",
    # Documents
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    # Database
    ".db",
    ".sqlite",
    ".sqlite3",
    # Fonts
    ".ttf",
    ".otf",
    ".woff",
    ".woff2",
    ".eot",
}

# Files to skip by name
SKIP_FILE_NAMES: Set[str] = {
    ".env",
    ".env.local",
    ".env.production",
    ".DS_Store",
    "Thumbs.db",
    ".gitignore",
    ".gitattributes",
}

# ==================================
# Mobile-First Language Mapping
# ==================================
# Note: DART is NOT in LangChain's Language enum.
# We handle Dart separately with custom DART_SEPARATORS.

LANGUAGE_MAPPING: Dict[str, Language] = {
    # Android Native
    ".kt": Language.KOTLIN,
    ".java": Language.JAVA,
    # iOS Native
    ".swift": Language.SWIFT,
    # Backend/Web
    ".py": Language.PYTHON,
    ".js": Language.JS,
    ".jsx": Language.JS,
    ".ts": Language.TS,
    ".tsx": Language.TS,
    ".go": Language.GO,
    ".rs": Language.RUST,
    # Additional
    ".rb": Language.RUBY,
    ".php": Language.PHP,
    ".scala": Language.SCALA,
    ".c": Language.C,
    ".cpp": Language.CPP,
    ".h": Language.C,
    ".hpp": Language.CPP,
    ".cs": Language.CSHARP,
}

# Config files that must be indexed with text splitter (contain important metadata)
IMPORTANT_CONFIG_FILES: Set[str] = {
    "pubspec.yaml",      # Flutter version & dependencies
    "pubspec.lock",      # Flutter locked versions (optional, but useful)
    "AndroidManifest.xml",  # Android permissions & config
    "Info.plist",        # iOS app config
    "Podfile",           # iOS dependencies
    "build.gradle",      # Android build config
    "build.gradle.kts",  # Kotlin DSL build config
    "settings.gradle",   # Android project settings
    "Package.swift",     # Swift package config
    "Cargo.toml",        # Rust config
    "go.mod",            # Go module config
    "package.json",      # Node.js config
    "requirements.txt",  # Python dependencies
    "pyproject.toml",    # Python project config
}


# ==================================
# Phase 3.8: Code Structure Extraction
# ==================================
# Compiled regex patterns for Bridge Intelligence (Flutter ↔ Native tracing).
# Compiled at module level for performance (singleton patterns).
#
# LIMITATION: Only supports String Literals extraction.
# Dynamic strings (e.g., invokeMethod('prefix_$id') or METHOD_CONST)
# are intentionally NOT captured to avoid false positives.

# --- Dart Patterns (Outgoing Bridge Calls) ---
# Captures: channel.invokeMethod('method_name')
_RE_DART_BRIDGE = re.compile(r'\.invokeMethod\s*\(\s*[\'"]([^\'"]+)[\'"]')

# Captures: import 'package:package_name/...';
_RE_DART_IMPORT = re.compile(r'^\s*import\s+[\'"]package:([^/]+)/', re.MULTILINE)

# Captures: class ClassName
_RE_DART_CLASS = re.compile(r'\bclass\s+(\w+)')

# --- Kotlin/Java Patterns (Incoming Bridge Handlers) ---
# Covers:
#   1. if (call.method == "name")       -> Classic if-else
#   2. case "name":                     -> Java switch-case
#   3. "name" ->                        -> Kotlin when expression
_RE_KT_BRIDGE = re.compile(
    r'call\.method\s*==\s*[\'"]([^\'"]+)[\'"]|'  # if-else
    r'case\s*[\'"]([^\'"]+)[\'"]|'               # switch-case
    r'[\'"]([^\'"]+)[\'"]\s*->'                   # kotlin when
)

# Captures: class ClassName
_RE_KT_CLASS = re.compile(r'\bclass\s+(\w+)')

# Captures: fun functionName(
_RE_KT_FUNC = re.compile(r'\bfun\s+(\w+)\s*\(')

# Captures: public/private void methodName( (Java methods)
_RE_JAVA_METHOD = re.compile(
    r'(?:public|private|protected)?\s*(?:static)?\s*\w+\s+(\w+)\s*\('
)

# --- Swift/ObjC Patterns (Incoming Bridge Handlers) ---
# Covers: if call.method == "name"
_RE_SWIFT_BRIDGE = re.compile(r'call\.method\s*==\s*[\'"]([^\'"]+)[\'"]')

# Captures: class ClassName
_RE_SWIFT_CLASS = re.compile(r'\bclass\s+(\w+)')

# Captures: func functionName(
_RE_SWIFT_FUNC = re.compile(r'\bfunc\s+(\w+)\s*\(')

# --- System Imports Filter (Blacklist) ---
# These are filtered out from imported_modules to reduce noise.
_SYSTEM_IMPORTS: frozenset = frozenset({
    # Dart/Flutter built-in
    "dart", "flutter", "async", "collection", "convert", "io", "math",
    "typed_data", "meta", "path", "http",
    # Android/Java
    "java", "kotlin", "android", "androidx", "com.google",
    # iOS/Swift
    "swift", "foundation", "uikit", "swiftui", "combine", "coregraphics",
})


class GitIngestor:
    """
    Production-grade service for ingesting code from GitHub repositories.
    
    This service handles the complete flow:
    1. Clone repository to temporary directory
    2. Clean .git folder to save space
    3. Walk directory tree with intelligent filtering
    4. Apply language-aware code chunking (with custom Dart support)
    5. Enrich chunks with metadata
    6. Index into vector store
    7. Cleanup temporary files (guaranteed via finally block)
    
    Attributes:
        vector_service: Service for vector database operations.
        embedding_service: Service for generating embeddings.
        task_id: Unique identifier for this ingestion task.
    """
    
    def __init__(
        self,
        vector_service: Optional[VectorService] = None,
        embedding_service: Optional[EmbeddingService] = None,
        state_manager: Optional["StateManager"] = None,  # Phase 3
        repo_config: Optional["RepoConfig"] = None,  # NEW: Phase 3.6
    ) -> None:
        """
        Initialize the GitIngestor.
        
        Args:
            vector_service: Optional VectorService instance.
            embedding_service: Optional EmbeddingService instance.
            state_manager: Optional StateManager for incremental ingestion (Phase 3).
            repo_config: Optional RepoConfig for multi-repo metadata (Phase 3.6).
        """
        self._vector_service = vector_service
        self._embedding_service = embedding_service
        self._state_manager = state_manager
        self._repo_config = repo_config  # NEW: Phase 3.6 (repo_url, repo_category)
        self._activity_logger = ActivityLogger()  # Phase 3.5
        self.task_id: str = str(uuid.uuid4())
        
        # Phase 4: AST-based chunking
        self._code_parser = CodeParser()
        self._ast_chunker = ASTChunker(
            code_parser=self._code_parser,
            max_chunk_size=get_settings().chunk_size,
            timeout_seconds=2.0,
        )
        
        # Statistics for logging
        self._stats: Dict[str, int] = {
            "files_processed": 0,
            "files_skipped_size": 0,
            "files_skipped_binary": 0,
            "files_skipped_encoding": 0,
            "chunks_created": 0,
            "dart_files_processed": 0,
            # Phase 4: AST chunking stats
            "ast_success_count": 0,
            "ast_timeout_count": 0,
            "ast_syntax_error_count": 0,
            "ast_error_count": 0,
            "character_fallback_count": 0,
        }
    
    async def _get_vector_service(self) -> VectorService:
        """Get or fetch the vector service."""
        if self._vector_service is None:
            self._vector_service = await get_vector_service()
        return self._vector_service
    
    async def _get_embedding_service(self) -> EmbeddingService:
        """Get or fetch the embedding service."""
        if self._embedding_service is None:
            self._embedding_service = await get_embedding_service()
        return self._embedding_service
    
    def _get_state_manager(self):
        """Get or create StateManager instance."""
        if self._state_manager is None:
            from app.core.state_manager import StateManager
            self._state_manager = StateManager()
        return self._state_manager
    
    # ==================================
    # Phase 3.7.3: Project Auto-Discovery
    # ==================================
    
    def _auto_discover_project_tag(self, repo_url: str) -> Optional[str]:
        """
        Auto-discover project tag from repo URL using ProjectService patterns.
        
        Uses ProjectRegistry pattern matching to link repository to a project.
        This enables Super App scenarios where multiple repos belong to one project.
        
        Args:
            repo_url: Repository URL to match against patterns.
            
        Returns:
            Project tag (str) if matched, None otherwise.
        """
        # Guard clause: Handle empty/None URLs
        if not repo_url or not repo_url.strip():
            logger.warning(
                "⚠️ Cannot auto-discover project: repo_url is empty or None"
            )
            return None
        
        try:
            project_service = ProjectService()
            project = project_service.find_project_by_pattern("git", repo_url)
            
            if project:
                logger.info(
                    "🔗 Repository '%s' matched Project '%s' via pattern",
                    repo_url,
                    project.tag,
                )
                return project.tag
            else:
                logger.warning(
                    "⚠️ No project pattern matches '%s'. Chunk will be un-tagged.",
                    repo_url,
                )
                return None
                
        except Exception as e:
            logger.warning(
                "Failed to auto-discover project for '%s': %s",
                repo_url,
                str(e),
            )
            return None
    
    # ==================================
    # Phase 3.8: Code Structure Extraction
    # ==================================
    
    def _extract_code_structure(
        self,
        content: str,
        extension: str,
    ) -> Dict[str, List[str]]:
        """
        Extract structural metadata from code for Bridge Intelligence.
        
        Enables cross-layer tracing (Flutter ↔ Native) by extracting:
        - bridge_keys: MethodChannel method invocations/handlers
        - imports: Package dependencies (filtered, no system imports)
        - definitions: Class/Function names defined in file
        
        LIMITATION: Only supports String Literals extraction.
        Dynamic strings (e.g., invokeMethod('prefix_$id') or METHOD_CONST)
        are intentionally NOT captured to avoid false positives.
        
        Args:
            content: Raw file content.
            extension: File extension (e.g., ".dart", ".kt", ".swift").
        
        Returns:
            Dict with keys: bridge_keys, imports, definitions (all List[str]).
        """
        result: Dict[str, List[str]] = {
            "bridge_keys": [],
            "imports": [],
            "definitions": [],
        }
        
        ext = extension.lower()
        
        if ext == ".dart":
            # Bridge: invokeMethod calls (outgoing to Native)
            result["bridge_keys"] = _RE_DART_BRIDGE.findall(content)
            
            # Imports: package dependencies (filter system imports)
            raw_imports = _RE_DART_IMPORT.findall(content)
            result["imports"] = [
                pkg for pkg in raw_imports
                if pkg.lower() not in _SYSTEM_IMPORTS
            ]
            
            # Definitions: class names
            result["definitions"] = _RE_DART_CLASS.findall(content)
        
        elif ext in (".kt", ".java"):
            # Bridge: incoming MethodChannel handlers
            matches = _RE_KT_BRIDGE.findall(content)
            # Flatten tuples (regex groups) and filter empty strings
            result["bridge_keys"] = [
                m for tup in matches for m in tup if m
            ]
            
            # Definitions: classes + functions
            classes = _RE_KT_CLASS.findall(content)
            if ext == ".kt":
                funcs = _RE_KT_FUNC.findall(content)
            else:
                funcs = _RE_JAVA_METHOD.findall(content)
            result["definitions"] = classes + funcs
        
        elif ext in (".swift", ".m"):
            # Bridge: incoming MethodChannel handlers
            result["bridge_keys"] = _RE_SWIFT_BRIDGE.findall(content)
            
            # Definitions: classes + functions
            classes = _RE_SWIFT_CLASS.findall(content)
            funcs = _RE_SWIFT_FUNC.findall(content)
            result["definitions"] = classes + funcs
        
        return result
    
    # ==================================
    # Safety Guard Functions
    # ==================================
    
    @staticmethod
    def is_binary_file(file_path: Path, sample_size: int = 1024) -> bool:
        """
        Check if a file is binary by looking for null bytes.
        
        Binary files contain null bytes (\0) while text files typically don't.
        This is a fast heuristic that works for most cases.
        
        Args:
            file_path: Path to the file to check.
            sample_size: Number of bytes to read for checking.
            
        Returns:
            True if file appears to be binary, False otherwise.
        """
        try:
            with open(file_path, "rb") as f:
                sample = f.read(sample_size)
                # Null byte indicates binary content
                return b"\0" in sample
        except Exception as e:
            logger.warning("Error checking binary status of %s: %s", file_path, e)
            return True  # Assume binary on error (safe default)
    
    @staticmethod
    def is_file_too_large(file_path: Path) -> bool:
        """
        Check if file exceeds the maximum allowed size.
        
        Large files can cause memory issues and often contain
        generated code or data that isn't useful for RAG.
        
        Args:
            file_path: Path to the file to check.
            
        Returns:
            True if file exceeds MAX_FILE_SIZE, False otherwise.
        """
        try:
            return file_path.stat().st_size > MAX_FILE_SIZE
        except Exception:
            return True  # Assume too large on error
    
    @staticmethod
    def safe_read_file(file_path: Path) -> Optional[str]:
        """
        Safely read a text file with encoding error handling.
        
        Tries UTF-8 first, then falls back to latin-1 if that fails.
        Uses errors='replace' to handle any remaining encoding issues.
        
        Args:
            file_path: Path to the file to read.
            
        Returns:
            File content as string, or None if reading failed.
        """
        encodings = ["utf-8", "latin-1", "cp1252"]
        
        for encoding in encodings:
            try:
                with open(file_path, "r", encoding=encoding, errors="replace") as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
            except Exception as e:
                logger.warning("Error reading %s with %s: %s", file_path, encoding, e)
                continue
        
        logger.warning("Failed to read file with all encodings: %s", file_path)
        return None
    
    def should_skip_file(self, file_path: Path, relative_path: str) -> Tuple[bool, str]:
        """
        Determine if a file should be skipped from processing.
        
        Checks multiple criteria in order of efficiency (fastest first):
        1. File name in skip list
        2. File extension in skip list
        3. File too large
        4. Binary file detection
        
        Args:
            file_path: Absolute path to the file.
            relative_path: Path relative to repo root.
            
        Returns:
            Tuple of (should_skip: bool, reason: str).
        """
        file_name = file_path.name
        extension = file_path.suffix.lower()
        
        # Check skip by name
        if file_name in SKIP_FILE_NAMES:
            return True, "filename_blocked"
        
        # Check skip by extension
        if extension in SKIP_FILE_EXTENSIONS:
            return True, "extension_blocked"
        
        # Check file size
        if self.is_file_too_large(file_path):
            self._stats["files_skipped_size"] += 1
            logger.warning(
                "Skipping large file (>%dKB): %s",
                MAX_FILE_SIZE // 1024,
                relative_path,
            )
            return True, "too_large"
        
        # Check if binary (most expensive check, do last)
        if self.is_binary_file(file_path):
            self._stats["files_skipped_binary"] += 1
            logger.debug("Skipping binary file: %s", relative_path)
            return True, "binary"
        
        return False, ""
    
    def should_skip_directory(self, dir_name: str) -> bool:
        """
        Check if a directory should be skipped during walk.
        
        Args:
            dir_name: Name of the directory (not full path).
            
        Returns:
            True if directory should be skipped.
        """
        return dir_name in SKIP_DIRECTORIES or dir_name.startswith(".")
    
    # ==================================
    # Dart Type Detection
    # ==================================
    
    @staticmethod
    def detect_dart_type(file_path: Path, content: str) -> str:
        """
        Detect the type of Dart file for enhanced metadata.
        
        Categories:
        - "widget": Contains StatelessWidget or StatefulWidget (UI components)
        - "test": Test files (*_test.dart)
        - "model": Data model files
        - "controller": Controller/BLoC/Provider files
        - "code": General Dart code
        
        Args:
            file_path: Path to the Dart file.
            content: File content.
            
        Returns:
            Dart type string for metadata.
        """
        file_name = file_path.name.lower()
        
        # Check test files first (by naming convention)
        if file_name.endswith("_test.dart"):
            return "test"
        
        # Check content for widget patterns
        if "StatelessWidget" in content or "StatefulWidget" in content:
            return "widget"
        
        # Check for common patterns
        if "ChangeNotifier" in content or "Cubit" in content or "Bloc" in content:
            return "controller"
        
        if file_name.endswith("_model.dart") or "class " in content and "toJson" in content:
            return "model"
        
        # Check for screen/page patterns
        if "Screen" in file_name or "Page" in file_name:
            return "widget"
        
        return "code"
    
    # ==================================
    # Chunking Functions
    # ==================================
    
    async def get_chunks(self, file_path: Path, content: str) -> List[Dict[str, Any]]:
        """
        Get chunks using AST-based strategy with robust fallback.
        
        Phase 4 (Week 2): AST-aware chunking that respects code boundaries.
        
        CRITICAL: Includes timeout (2s) and exception handling to prevent crashes.
        
        Priority order:
        1. Code files (.dart, .kt, .java, .py, .js, .ts) -> AST-based chunking
        2. Config files (yaml, json, md) -> Character-based chunking
        3. Fallback -> Character-based chunking
        
        Args:
            file_path: Path to the file.
            content: File content as string.
            
        Returns:
            List of chunk dictionaries with keys: content, line_start, line_end,
            chunk_type, function_name, ast_node_type.
        """
        extension = file_path.suffix.lower()
        language = self.detect_language(file_path)
        
        # Try AST-based chunking for code files
        if extension in [".dart", ".kt", ".java", ".swift", ".py", ".js", ".ts", ".tsx", ".go", ".rs"]:
            try:
                # ⚠️ CRITICAL: Add 2-second timeout to prevent hanging on huge files
                chunks = await self._ast_chunker.chunk_by_ast(
                    content=content,
                    language=language,
                    file_path=str(file_path),
                )
                
                self._stats["ast_success_count"] += 1
                logger.debug(
                    f"✅ AST chunking successful for {file_path.name}: "
                    f"{len(chunks)} chunks created"
                )
                return chunks
            
            except asyncio.TimeoutError:
                logger.warning(
                    f"⏱️ AST parsing timeout for {file_path.name} (>2s). "
                    f"Falling back to character chunking."
                )
                self._stats["ast_timeout_count"] += 1
            
            except SyntaxError as e:
                logger.warning(
                    f"⚠️ Syntax error in {file_path.name}: {e}. "
                    f"Using character chunking (file may have compile errors)."
                )
                self._stats["ast_syntax_error_count"] += 1
            
            except Exception as e:
                logger.error(
                    f"❌ AST chunking failed for {file_path.name}: {e}. "
                    f"Falling back to character chunking."
                )
                self._stats["ast_error_count"] += 1
        
        # Fallback to character-based chunking
        self._stats["character_fallback_count"] += 1
        return self._character_chunk(file_path, content)
    
    def _character_chunk(self, file_path: Path, content: str) -> List[Dict[str, Any]]:
        """
        Fallback: Character-based chunking using the old text splitter logic.
        
        Args:
            file_path: Path to the file.
            content: File content.
        
        Returns:
            List of chunk dictionaries.
        """
        file_name = file_path.name
        extension = file_path.suffix.lower()
        settings = get_settings()
        
        # Get appropriate splitter based on file type
        if extension == ".dart":
            splitter = RecursiveCharacterTextSplitter(
                separators=DART_SEPARATORS,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                length_function=len,
                is_separator_regex=False,
            )
        elif file_name in IMPORTANT_CONFIG_FILES:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                length_function=len,
            )
        elif extension in LANGUAGE_MAPPING:
            language = LANGUAGE_MAPPING[extension]
            splitter = RecursiveCharacterTextSplitter.from_language(
                language=language,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )
        else:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                length_function=len,
            )
        
        # Split into text chunks
        text_chunks = splitter.split_text(content)
        
        # Convert to chunk dictionaries
        chunks = []
        current_line = 1
        for i, chunk_text in enumerate(text_chunks):
            lines_in_chunk = chunk_text.count('\n') + 1
            chunks.append({
                "content": chunk_text,
                "line_start": current_line,
                "line_end": current_line + lines_in_chunk - 1,
                "chunk_type": "paragraph",
                "function_name": None,
                "ast_node_type": "text",
            })
            current_line += lines_in_chunk
        
        return chunks
    
    def detect_language(self, file_path: Path) -> str:
        """
        Detect the programming language of a file.
        
        Args:
            file_path: Path to the file.
            
        Returns:
            Language name as string (e.g., "dart", "kotlin", "unknown").
        """
        extension = file_path.suffix.lower()
        
        # Map common extensions to language names
        language_names: Dict[str, str] = {
            ".dart": "dart",
            ".kt": "kotlin",
            ".java": "java",
            ".swift": "swift",
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "typescript",
            ".go": "go",
            ".rs": "rust",
            ".rb": "ruby",
            ".php": "php",
            ".c": "c",
            ".cpp": "cpp",
            ".h": "c",
            ".hpp": "cpp",
            ".cs": "csharp",
            ".scala": "scala",
            ".yaml": "yaml",
            ".yml": "yaml",
            ".json": "json",
            ".xml": "xml",
            ".md": "markdown",
            ".html": "html",
            ".css": "css",
            ".scss": "scss",
            ".sql": "sql",
        }
        
        return language_names.get(extension, "unknown")
    
    # ==================================
    # Repository Operations
    # ==================================
    
    @staticmethod
    def extract_repo_name(repo_url: str) -> str:
        """
        Extract repository name from GitHub URL.
        
        Handles various URL formats:
        - https://github.com/user/repo
        - https://github.com/user/repo.git
        - git@github.com:user/repo.git
        
        Args:
            repo_url: GitHub repository URL.
            
        Returns:
            Repository name (e.g., "repo").
        """
        # Remove trailing .git if present
        url = repo_url.rstrip("/").removesuffix(".git")
        
        # Extract last part of path
        return url.split("/")[-1]
    
    def clone_repository(
        self,
        repo_url: str,
        branch: str = "main",
    ) -> Path:
        """
        Clone a GitHub repository to temporary directory.
        
        Uses gitpython for cloning with shallow clone (depth=1)
        to minimize disk usage and clone time.
        
        Args:
            repo_url: GitHub repository URL.
            branch: Branch to clone (default: "main").
            
        Returns:
            Path to cloned repository.
            
        Raises:
            Exception: If cloning fails.
        """
        import git
        
        repo_name = self.extract_repo_name(repo_url)
        
        # Phase 3.6: Sanitize clone path with MD5 hash + UUID for strict isolation
        repo_hash = hashlib.md5(repo_url.encode()).hexdigest()[:12]
        short_uuid = uuid.uuid4().hex[:6]
        clone_path = Path(TEMP_REPOS_DIR) / f"{repo_name}_{repo_hash}_{short_uuid}"
        
        # Ensure parent directory exists
        clone_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Prepare authentication for private repos
        auth_url = repo_url
        settings = get_settings()
        if settings.gitlab_token:
            # Inject token into URL: https://oauth2:TOKEN@gitlab.com/...
            scheme, rest = repo_url.split("://", 1)
            auth_url = f"{scheme}://oauth2:{settings.gitlab_token}@{rest}"

        try:
            # 1. Clone repository
            logger.info("Cloning repository for incremental check: %s (branch: %s)", repo_url, branch)
            
            if os.path.exists(clone_path): # Changed temp_dir to clone_path
                shutil.rmtree(clone_path)
                
            git.Repo.clone_from( # Changed Repo to git.Repo
                auth_url,
                clone_path, # Changed temp_dir to clone_path
                branch=branch,
                depth=1,
                single_branch=True
            )
            logger.info("Successfully cloned repository")
            return clone_path
            
        except git.exc.GitCommandError as e:
            logger.error("Git clone failed: %s", str(e))
            raise
    
    @staticmethod
    def cleanup_git_folder(repo_path: Path) -> None:
        """
        Remove .git folder to save space.
        
        Args:
            repo_path: Path to cloned repository.
        """
        git_folder = repo_path / ".git"
        if git_folder.exists():
            shutil.rmtree(git_folder)
            logger.debug("Removed .git folder")
    
    @staticmethod
    def cleanup_repo(repo_path: Path) -> None:
        """
        Safely remove the entire cloned repository.
        
        Args:
            repo_path: Path to cloned repository.
        """
        if repo_path.exists():
            try:
                shutil.rmtree(repo_path)
                logger.info("Cleaned up repository at %s", repo_path)
            except Exception as e:
                logger.error("Failed to cleanup repository: %s", e)
    

    # ==================================
    # Phase 3: Incremental Engine (Git Diff Processing)
    # ==================================
    
    @staticmethod
    def _get_current_commit_hash(repo_path: Path) -> str:
        """
        Get current commit hash from a cloned repository.
        
        Args:
            repo_path: Path to cloned repository (must have .git folder).
            
        Returns:
            Current commit SHA (full 40-character hash).
            
        Raises:
            subprocess.CalledProcessError: If git command fails.
        """
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                check=True,
            )
            commit_hash = result.stdout.strip()
            logger.debug("Current commit hash: %s", commit_hash[:8])
            return commit_hash
        
        except subprocess.CalledProcessError as e:
            logger.error("Failed to get commit hash: %s", e.stderr)
            raise
    
    async def delete_vectors_by_file_path(
        self,
        file_path: str,
        repo_name: str,
        branch: str,
    ) -> int:
        """
        Delete all vectors for a specific file from Qdrant.
        
        Uses scroll API to find all matching points, then batch delete.
        This is called during incremental ingestion when files are deleted or renamed.
        
        Args:
            file_path: Relative file path (as stored in metadata).
            repo_name: Repository name for filtering.
            branch: Branch name for filtering.
            
        Returns:
            Number of points deleted.
        """
        vector_service = await self._get_vector_service()
        
        try:
            # Build filter for Qdrant
            filter_condition = {
                "must": [
                    {"key": "file_path", "match": {"value": file_path}},
                    {"key": "repo_name", "match": {"value": repo_name}},
                    {"key": "branch", "match": {"value": branch}},
                ]
            }
            
            # Scroll to find all matching points
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            
            qdrant_filter = Filter(
                must=[
                    FieldCondition(
                        key="file_path",
                        match=MatchValue(value=file_path),
                    ),
                    FieldCondition(
                        key="repo_name",
                        match=MatchValue(value=repo_name),
                    ),
                    FieldCondition(
                        key="branch",
                        match=MatchValue(value=branch),
                    ),
                ]
            )
            
            # Get client and search for matching points
            client = vector_service.client
            collection_name = vector_service.settings.collection_name  # FIX: use settings
            
            # Scroll through all matching points
            points_to_delete = []
            offset = None
            
            while True:
                scroll_result = await client.scroll(
                    collection_name=collection_name,
                    scroll_filter=qdrant_filter,
                    limit=100,
                    offset=offset,
                    with_payload=False,
                    with_vectors=False,
                )
                
                if not scroll_result[0]:
                    break
                
                points_to_delete.extend([point.id for point in scroll_result[0]])
                offset = scroll_result[1]
                
                if offset is None:
                    break
            
            # Delete points
            if points_to_delete:
                await client.delete(
                    collection_name=collection_name,
                    points_selector=points_to_delete,
                )
                logger.info(
                    "Deleted %d vectors for file: %s",
                    len(points_to_delete),
                    file_path,
                )
                return len(points_to_delete)
            else:
                logger.debug("No vectors found to delete for file: %s", file_path)
                return 0
        
        except Exception as e:
            logger.error("Failed to delete vectors for %s: %s", file_path, str(e))
            raise
    
    async def process_incremental(
        self,
        repo_url: str,
        branch: str,
        clone_url: Optional[str] = None,
        context_description: Optional[str] = None,
        file_context_map: Optional[Dict[str, str]] = None,
        project_tag: Optional[str] = None,  # NEW: Phase 3.7.3
    ) -> Dict[str, Any]:
        """
        Smart incremental ingestion with automatic mode detection.
        
        Decision Logic:
        1. No previous state → FULL INGEST
        2. Same commit hash → SKIP (no changes)
        3. Different commit hash → INCREMENTAL INGEST (git diff)
        
        Uses Tech Lead's specification: 2-dot git diff (Linear History).
        
        Args:
            repo_url: Repository URL.
            branch: Branch to process.
            clone_url: Optional authenticated clone URL (GitLab Enterprise).
            context_description: Optional context metadata (fallback).
            file_context_map: Phase 3.5.1 per-file context mapping.
            project_tag: Phase 3.7.3 explicit project tag (overrides auto-discovery).
            
        Returns:
            Dict with statistics (mode, files_processed, chunks_added, chunks_deleted).
        """
        repo_path: Optional[Path] = None
        repo_name = self.extract_repo_name(repo_url)
        state_manager = self._get_state_manager()
        
        # === Phase 3.7.3: Project Tag Resolution (Priority Logic) ===
        # 1. User Override (Highest Priority) - use explicitly passed tag
        final_project_tag = project_tag
        
        # 2. Auto-Discovery (If no override) - match from ProjectRegistry
        if not final_project_tag:
            final_project_tag = self._auto_discover_project_tag(repo_url)
            if final_project_tag:
                logger.info(
                    "🔗 Auto-linked repo '%s' to Project '%s'",
                    repo_url,
                    final_project_tag,
                )
        
        # 3. Fallback - log warning if still untagged
        if not final_project_tag:
            logger.warning(
                "⚠️ No project matched for '%s'. Chunking as un-tagged.",
                repo_url,
            )
        
        try:
            # Step 1: Clone repository (full clone for git diff)
            # If clone_url is provided, it already has authentication (from GitLabService.construct_clone_url)
            # Only inject token if using repo_url directly
            if clone_url:
                auth_url = clone_url  # Already authenticated
            else:
                # Prepare authentication for private repos
                settings = get_settings()
                auth_url = repo_url
                if settings.gitlab_token:
                     # Inject token into URL: https://oauth2:TOKEN@gitlab.com/...
                    scheme, rest = repo_url.split("://", 1)
                    auth_url = f"{scheme}://oauth2:{settings.gitlab_token}@{rest}"

            import git
            clone_path = Path(TEMP_REPOS_DIR) / f"{repo_name}_{self.task_id[:8]}"
            clone_path.parent.mkdir(parents=True, exist_ok=True)
            
            logger.info(
                "Cloning repository for incremental check: %s (branch: %s)",
                repo_url,
                branch,
            )
            
            # FULL clone (not shallow) để có git history cho diff
            git.Repo.clone_from(
                auth_url,
                clone_path,
                branch=branch,
                # NO depth=1 here - need full history for diff
            )
            repo_path = clone_path
            
            # Step 2: Get current commit hash
            current_commit = self._get_current_commit_hash(repo_path)
            logger.info("Current commit: %s", current_commit[:12])
            
            # Step 2A: PHASE 3.5.3 - Local Git Intelligence (Robust Integration)
            # Extract rich metadata (tickets, messages) from git history
            file_context_dict: Dict[str, Dict[str, Any]] = {}
            
            try:
                logger.info("🧠 Running LocalGitAnalyzer to extract git metadata...")
                analyzer = LocalGitAnalyzer(repo_path)
                
                # Determine range for analysis
                # CRITICAL: Get repo state BEFORE analysis to determine since_hash
                repo_state = state_manager.get_state(repo_url, branch)
                
                if repo_state is None:
                    # First Run → Full History Scan
                    since_hash = None
                    logger.info("First run detected → Analyzing full git history")
                else:
                    # Incremental → Analyze from last commit
                    since_hash = repo_state.last_commit_hash
                    logger.info(
                        "Incremental mode → Analyzing git log %s..%s",
                        since_hash[:8],
                        current_commit[:8],
                    )
                
                # Run analysis (non-blocking if fails)
                file_context_map = analyzer.analyze_changes(since_hash, current_commit)
                
                # Convert FileContext objects to Dict for metadata injection
                for file_path, context in file_context_map.items():
                    file_context_dict[file_path] = {
                        "ticket_ids": list(context.ticket_ids),  # Convert set to list
                        "commit_messages": context.commit_messages,
                        "intent_summary": context.to_intent_summary(),
                    }
                
                logger.info(
                    "✅ Git analysis complete: %d files with rich metadata",
                    len(file_context_dict),
                )
            
            except Exception as e:
                # NON-BLOCKING: Log warning but continue ingestion
                logger.warning(
                    "⚠️ LocalGitAnalyzer failed (non-blocking): %s. Continuing without git metadata.",
                    str(e),
                )
                file_context_dict = {}  # Empty dict → no metadata injection
            
            # Step 3: Get last ingested commit from state (re-query if needed)
            repo_state = state_manager.get_state(repo_url, branch)
            
            # DECISION TREE
            if repo_state is None:
                # NO PREVIOUS STATE → FULL INGEST
                logger.info("No previous state found → Running FULL INGEST")
                
                # Remove .git to save space after getting commit hash
                self.cleanup_git_folder(repo_path)
                
                # Run full ingest (with Phase 3.5.3 metadata)
                chunks = await self.walk_and_process_files(
                    repo_path, repo_name, branch, file_context_dict, final_project_tag
                )
                
                if not chunks:
                    logger.warning("No processable files found")
                    state_manager.update_state(
                        repo_url, branch, current_commit, 0, "full"
                    )
                    return {
                        "mode": "full",
                        "files_processed": 0,
                        "chunks_added": 0,
                        "chunks_deleted": 0,
                        "message": "No processable files found",
                    }
                
                # Generate embeddings and index
                embedding_service = await self._get_embedding_service()
                texts = [chunk["content"] for chunk in chunks]
                embeddings = await embedding_service.embed_texts(texts)
                
                vector_service = await self._get_vector_service()
                documents_added = await vector_service.add_documents(
                    documents=chunks,
                    dense_vectors=embeddings["dense"],
                    sparse_vectors=embeddings["sparse"],
                )
                
                # Update state
                state_manager.update_state(
                    repo_url, branch, current_commit, documents_added, "full"
                )
                
                logger.info(
                    "FULL INGEST completed: %d chunks from %d files",
                    documents_added,
                    self._stats["files_processed"],
                )
                
                return {
                    "mode": "full",
                    "files_processed": self._stats["files_processed"],
                    "chunks_added": documents_added,
                    "chunks_deleted": 0,
                    "message": f"Full ingest: {documents_added} chunks indexed",
                }
            
            last_commit = repo_state.last_commit_hash
            logger.info("Last ingested commit: %s", last_commit[:12])
            
            if current_commit == last_commit:
                # NO CHANGES → SKIP
                logger.info("No changes detected (same commit hash) → SKIP")
                return {
                    "mode": "skipped",
                    "files_processed": 0,
                    "chunks_added": 0,
                    "chunks_deleted": 0,
                    "message": "No changes since last ingestion",
                }
            
            # DIFFERENT COMMITS → INCREMENTAL INGEST
            logger.info("Commits differ → Running INCREMENTAL INGEST")
            
            # Step 4: Run git diff (2-dot strategy for Linear History)
            try:
                diff_result = subprocess.run(
                    ["git", "diff", "--name-status", f"{last_commit}..{current_commit}"],
                    cwd=repo_path,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                diff_output = diff_result.stdout.strip()
                
                if not diff_output:
                    logger.info("Git diff returned empty → No file changes")
                    state_manager.update_state(
                        repo_url, branch, current_commit, repo_state.total_chunks, "incremental"
                    )
                    return {
                        "mode": "incremental",
                        "files_processed": 0,
                        "chunks_added": 0,
                        "chunks_deleted": 0,
                        "message": "No file changes detected",
                    }
                
            except subprocess.CalledProcessError as e:
                # FALLBACK: Force push or history rewrite detected
                logger.warning(
                    "Git diff failed (likely force push): %s → Falling back to FULL INGEST",
                    e.stderr,
                )
                
                # Remove .git and run full ingest (fallback mode)
                self.cleanup_git_folder(repo_path)
                chunks = await self.walk_and_process_files(
                    repo_path, repo_name, branch, file_context_dict, final_project_tag
                )
                
                if chunks:
                    embedding_service = await self._get_embedding_service()
                    texts = [chunk["content"] for chunk in chunks]
                    embeddings = await embedding_service.embed_texts(texts)
                    
                    vector_service = await self._get_vector_service()
                    documents_added = await vector_service.add_documents(
                        documents=chunks,
                        dense_vectors=embeddings["dense"],
                        sparse_vectors=embeddings["sparse"],
                    )
                else:
                    documents_added = 0
                
                state_manager.update_state(
                    repo_url, branch, current_commit, documents_added, "full_fallback"
                )
                
                return {
                    "mode": "full_fallback",
                    "files_processed": self._stats["files_processed"],
                    "chunks_added": documents_added,
                    "chunks_deleted": 0,
                    "message": "Fallback to full ingest due to git history issues",
                }
            
            # Step 5: Parse diff output
            logger.info("Git diff output:\n%s", diff_output)
            
            files_to_ingest = []
            files_to_delete = []
            chunks_deleted_count = 0
            
            for line in diff_output.split("\n"):
                if not line.strip():
                    continue
                
                parts = line.split("\t", 1)
                if len(parts) < 2:
                    continue
                
                status = parts[0]
                file_path = parts[1]
                
                # Apply file filtering (same as walk_and_process_files)
                file_path_obj = repo_path / file_path
                should_skip, _ = self.should_skip_file(file_path_obj, file_path)
                
                if should_skip:
                    logger.debug("Skipping filtered file: %s", file_path)
                    continue
                
                if status.startswith("A") or status.startswith("M"):
                    # Added or Modified → Ingest
                    if status.startswith("M"):
                        # Modified → Delete old vectors first
                        files_to_delete.append(file_path)
                    files_to_ingest.append(file_path)
                
                elif status.startswith("D"):
                    # Deleted → Delete vectors only
                    files_to_delete.append(file_path)
                
                elif status.startswith("R"):
                    # Renamed → Delete old + Ingest new
                    # Format: "R100\told_path\tnew_path"
                    paths = parts[1].split("\t")
                    if len(paths) == 2:
                        old_path, new_path = paths
                        files_to_delete.append(old_path)
                        
                        # Check if new path should be ingested
                        new_path_obj = repo_path / new_path
                        should_skip_new, _ = self.should_skip_file(new_path_obj, new_path)
                        if not should_skip_new:
                            files_to_ingest.append(new_path)
            
            logger.info(
                "Incremental analysis: %d files to ingest, %d files to delete vectors",
                len(files_to_ingest),
                len(files_to_delete),
            )
            
            # Step 6: Delete old vectors
            for file_path in files_to_delete:
                deleted = await self.delete_vectors_by_file_path(
                    file_path, repo_name, branch
                )
                chunks_deleted_count += deleted
            
            # Step 7: Process new/modified files
            chunks = []
            for file_path in files_to_ingest:
                file_path_obj = repo_path / file_path
                
                # Read file
                content = self.safe_read_file(file_path_obj)
                if content is None or not content.strip():
                    continue
                
                # Get chunks using AST-based chunking (Phase 4)
                file_chunk_dicts = await self.get_chunks(file_path_obj, content)
                
                # Detect language
                language = self.detect_language(file_path_obj)
                
                # Build metadata
                base_metadata = {
                    "source": "github",
                    "repo_name": repo_name,
                    "branch": branch,
                    "file_path": file_path,
                    "absolute_file_path": str(file_path_obj),  # CRITICAL FIX: Save absolute path for Adaptive Context
                    "language": language,
                    # Phase 4: Adaptive Context Loading - File size metadata
                    "file_line_count": content.count('\n') + 1,
                    "file_size_bytes": len(content.encode('utf-8')),
                }
                
                # === Phase 3.6: Multi-Repo Infrastructure (Incremental Mode) ===
                if self._repo_config:
                    base_metadata["repo_url"] = self._repo_config.url
                    base_metadata["repo_category"] = self._repo_config.category.value
                    
                    # Phase 3.6.1: Context Enrichment
                    if self._repo_config.context_description:
                        base_metadata["repo_description"] = self._repo_config.context_description
                else:
                    raise ValueError(
                        "repo_url is required for incremental ingestion (Phase 3.6). "
                        "Please provide RepoConfig to GitIngestor constructor."
                    )
                
                # === Phase 3.7.3: Project Tag Injection (Incremental Mode) ===
                if final_project_tag:
                    base_metadata["project_tag"] = final_project_tag
                
                # === Phase 3.8: Code Structure & Bridge Intelligence ===
                code_structure = self._extract_code_structure(
                    content, file_path_obj.suffix
                )
                if code_structure["bridge_keys"]:
                    base_metadata["bridge_keys"] = code_structure["bridge_keys"]
                if code_structure["imports"]:
                    base_metadata["imported_modules"] = code_structure["imports"]
                if code_structure["definitions"]:
                    base_metadata["defined_symbols"] = code_structure["definitions"]
                
                # Dart special metadata
                if language == "dart":
                    dart_type = self.detect_dart_type(file_path_obj, content)
                    base_metadata["dart_type"] = dart_type
                    self._stats["dart_files_processed"] += 1
                
                # Phase 3.5.3: Local Git Intelligence (Rich Metadata)
                # Inject ticket_ids, commit_messages, intent_summary from analyzer
                if file_path in file_context_dict:
                    git_context = file_context_dict[file_path]
                    base_metadata["ticket_ids"] = git_context["ticket_ids"]
                    base_metadata["commit_messages"] = git_context["commit_messages"]
                    base_metadata["intent_summary"] = git_context["intent_summary"]
                    logger.debug(
                        "Injected git metadata for %s: %d tickets, %d commits",
                        file_path,
                        len(git_context["ticket_ids"]),
                        len(git_context["commit_messages"]),
                    )
                
                # Phase 3.5.1: Per-file context mapping (priority over global context)
                if file_context_map and file_path in file_context_map:
                    # Use per-file context from Multi-MR analysis
                    base_metadata["context_description"] = file_context_map[file_path]
                elif context_description:
                    # Fallback to global context description
                    base_metadata["context_description"] = context_description
                
                # Create chunks (Phase 4: Enhanced with AST metadata)
                for i, chunk_dict in enumerate(file_chunk_dicts):
                    chunk_doc = {
                        **base_metadata,
                        # Phase 4: AST metadata
                        "chunk_type": chunk_dict.get("chunk_type", "paragraph"),
                        "function_name": chunk_dict.get("function_name"),
                        "line_start": chunk_dict.get("line_start"),
                        "line_end": chunk_dict.get("line_end"),
                        "ast_node_type": chunk_dict.get("ast_node_type"),
                        "content": chunk_dict.get("content", ""),
                        "chunk_id": i,
                        "total_chunks": len(file_chunk_dicts),
                    }
                    chunks.append(chunk_doc)
                
                self._stats["files_processed"] += 1
                self._stats["chunks_created"] += len(file_chunk_dicts)
            
            # Step 8: Generate embeddings and index new chunks
            chunks_added_count = 0
            if chunks:
                embedding_service = await self._get_embedding_service()
                texts = [chunk["content"] for chunk in chunks]
                embeddings = await embedding_service.embed_texts(texts)
                
                vector_service = await self._get_vector_service()
                chunks_added_count = await vector_service.add_documents(
                    documents=chunks,
                    dense_vectors=embeddings["dense"],
                    sparse_vectors=embeddings["sparse"],
                )
            
            # Step 9: Update state
            new_total = (repo_state.total_chunks + chunks_added_count - chunks_deleted_count)
            state_manager.update_state(
                repo_url, branch, current_commit, new_total, "incremental"
            )
            
            logger.info(
                "INCREMENTAL INGEST completed: +%d chunks, -%d chunks, %d files processed",
                chunks_added_count,
                chunks_deleted_count,
                len(files_to_ingest),
            )
            
            return {
                "mode": "incremental",
                "files_processed": len(files_to_ingest),
                "chunks_added": chunks_added_count,
                "chunks_deleted": chunks_deleted_count,
                "message": f"Incremental: +{chunks_added_count} chunks, -{chunks_deleted_count} chunks",
            }
        
        except Exception as e:
            logger.error("Incremental ingestion failed: %s", str(e))
            raise
        
        finally:
            # Cleanup
            if repo_path is not None and repo_path.exists():
                self.cleanup_repo(repo_path)
    

    # ==================================
    # Main Processing Pipeline
    # ==================================
    
    async def walk_and_process_files(
        self,
        repo_path: Path,
        repo_name: str,
        branch: str,
        file_context_dict: Optional[Dict[str, Dict[str, Any]]] = None,
        project_tag: Optional[str] = None,  # NEW: Phase 3.7.3
    ) -> List[Dict[str, Any]]:
        """
        Walk repository and process all eligible files.
        
        Applies filtering, chunking, and metadata enrichment
        for each processable file. Special handling for Dart files
        with dart_type metadata.
        
        Args:
            repo_path: Path to cloned repository.
            repo_name: Name of the repository.
            branch: Git branch name.
            file_context_dict: Phase 3.5.3 git metadata (ticket_ids, commit_messages, intent_summary).
            project_tag: Phase 3.7.3 project tag for chunk association.
            
        Returns:
            List of document chunks with metadata.
        """
        # Default to empty dict if not provided
        if file_context_dict is None:
            file_context_dict = {}
        
        chunks: List[Dict[str, Any]] = []
        
        for root, dirs, files in os.walk(repo_path):
            # Filter directories in-place (modifies dirs to skip them)
            dirs[:] = [d for d in dirs if not self.should_skip_directory(d)]
            
            for file_name in files:
                file_path = Path(root) / file_name
                relative_path = str(file_path.relative_to(repo_path))
                
                # Check if file should be skipped
                should_skip, reason = self.should_skip_file(file_path, relative_path)
                if should_skip:
                    continue
                
                # Read file content safely
                content = self.safe_read_file(file_path)
                if content is None:
                    self._stats["files_skipped_encoding"] += 1
                    continue
                
                # Skip empty files
                if not content.strip():
                    continue
                
                # Get chunks using AST-based chunking (Phase 4)
                file_chunk_dicts = await self.get_chunks(file_path, content)
                
                # Detect language for metadata
                language = self.detect_language(file_path)
                
                # Build base metadata
                base_metadata = {
                    "content": "",  # Will be set per chunk
                    "source": "github",
                    "repo_name": repo_name,
                    "branch": branch,
                    "file_path": relative_path,
                    "absolute_file_path": str(file_path),  # CRITICAL FIX: Save absolute path for Adaptive Context
                    "language": language,
                    # Phase 4: Adaptive Context Loading - File size metadata
                    "file_line_count": content.count('\n') + 1,
                    "file_size_bytes": len(content.encode('utf-8')),
                }
                
                # === Phase 3.6: Multi-Repo Infrastructure ===
                # Inject repo_url and repo_category from RepoConfig
                if self._repo_config:
                    base_metadata["repo_url"] = self._repo_config.url
                    base_metadata["repo_category"] = self._repo_config.category.value
                    
                    # Phase 3.6.1: Context Enrichment
                    if self._repo_config.context_description:
                        base_metadata["repo_description"] = self._repo_config.context_description
                else:
                    # Code-level enforcement: repo_url MUST NOT be None for new ingestions
                    raise ValueError(
                        "repo_url is required for new ingestions (Phase 3.6). "
                        "Please provide RepoConfig to GitIngestor constructor."
                    )
                
                # === Phase 3.7.3: Project Tag Injection ===
                if project_tag:
                    base_metadata["project_tag"] = project_tag
                
                # === Phase 3.8: Code Structure & Bridge Intelligence ===
                code_structure = self._extract_code_structure(
                    content, file_path.suffix
                )
                if code_structure["bridge_keys"]:
                    base_metadata["bridge_keys"] = code_structure["bridge_keys"]
                if code_structure["imports"]:
                    base_metadata["imported_modules"] = code_structure["imports"]
                if code_structure["definitions"]:
                    base_metadata["defined_symbols"] = code_structure["definitions"]
                
                # === DART SPECIAL METADATA ===
                # Add dart_type for enhanced Dart file categorization
                if language == "dart":
                    dart_type = self.detect_dart_type(file_path, content)
                    base_metadata["dart_type"] = dart_type
                    self._stats["dart_files_processed"] += 1
                    logger.debug(
                        "Dart file %s detected as type: %s",
                        relative_path,
                        dart_type,
                    )
                
                # Phase 3.5.3: Local Git Intelligence (Rich Metadata)
                # Inject ticket_ids, commit_messages, intent_summary from analyzer
                if relative_path in file_context_dict:
                    git_context = file_context_dict[relative_path]
                    base_metadata["ticket_ids"] = git_context["ticket_ids"]
                    base_metadata["commit_messages"] = git_context["commit_messages"]
                    base_metadata["intent_summary"] = git_context["intent_summary"]
                    logger.debug(
                        "Injected git metadata for %s: %d tickets, %d commits",
                        relative_path,
                        len(git_context["commit_messages"]),
                        len(git_context["commit_messages"]),
                    )
                
                # Create chunk documents with metadata (Phase 4: Enhanced with AST metadata)
                for i, chunk_dict in enumerate(file_chunk_dicts):
                    chunk_doc = {
                        **base_metadata,
                        # Phase 4: AST metadata
                        "chunk_type": chunk_dict.get("chunk_type", "paragraph"),
                        "function_name": chunk_dict.get("function_name"),
                        "line_start": chunk_dict.get("line_start"),
                        "line_end": chunk_dict.get("line_end"),
                        "ast_node_type": chunk_dict.get("ast_node_type"),
                        "content": chunk_dict.get("content", ""),
                        "chunk_id": i,
                        "total_chunks": len(file_chunk_dicts),
                    }
                    chunks.append(chunk_doc)
                
                self._stats["files_processed"] += 1
                self._stats["chunks_created"] += len(file_chunk_dicts)
                
                logger.debug(
                    "Processed %s: %d chunks (%s)",
                    relative_path,
                    len(file_chunk_dicts),
                    language,
                )
        
        return chunks


# ==================================
# Background Task Function
# ==================================


async def run_git_ingestion(
    repo_url: str,
    branch: str = "main",
    task_id: Optional[str] = None,
    clone_url: Optional[str] = None,
    context_description: Optional[str] = None,
    file_context_map: Optional[Dict[str, str]] = None,
    project_tag: Optional[str] = None,  # NEW: Phase 3.7.3
    local_path: bool = False,  # NEW: Local directory ingestion
) -> Dict[str, Any]:
    """
    Run git ingestion as a background task (Phase 3: Smart Mode).
    
    NEW: Supports local_path=True for ingesting from local directories.
    
    This function is designed to be called from FastAPI's BackgroundTasks.
    Automatically detects Full vs Incremental mode using StateManager.
    
    Args:
        repo_url: GitHub repository URL or local directory path.
        branch: Branch to clone (ignored if local_path=True).
        task_id: Optional task ID for tracking.
        clone_url: Optional authenticated clone URL (GitLab Enterprise).
        context_description: Optional context metadata for RAG (fallback).
        file_context_map: Phase 3.5.1 per-file context mapping.
        project_tag: Phase 3.7.3 explicit project tag override.
        local_path: If True, repo_url is a local directory (skip cloning).
        
    Returns:
        Dict with ingestion results and mode stats.
    """
    import time
    from app.core.state_manager import StateManager
    from app.schemas.repo_config import RepoConfig, RepoCategory
    from app.core.task_manager import get_task_manager  # NEW: Phase 3.8.1
    from pathlib import Path as PathlibPath


    # Get Task Manager instance
    task_manager = get_task_manager()
    
    # Update status to PROCESSING
    if task_id:
        task_manager.update_progress(
            task_id=task_id,
            message="Initializing ingestion...",
            delta=0
        )
    
    # Create RepoConfig from parameters (Phase 3.6 requirement)
    repo_config = RepoConfig(
        url=repo_url,
        branch=branch,
        category=RepoCategory.MAIN,
        clone_url=clone_url,
        context_description=context_description,
        project_tag=project_tag,  # Phase 3.7.3
    )
    
    # Initialize components with RepoConfig
    ingestor = GitIngestor(
        state_manager=StateManager(),  # Singleton instance
        repo_config=repo_config,  # Phase 3.6: Required for metadata injection
    )
    activity_logger = ActivityLogger()  # Singleton instance
    
    if task_id:
        ingestor.task_id = task_id
    
    # Extract repo name
    if local_path:
        repo_name = PathlibPath(repo_url).name
    else:
        repo_name = GitIngestor.extract_repo_name(repo_url)
    
    start_time = time.time()
    
    logger.info(
        "Starting smart git ingestion: %s (branch: %s, local_path: %s)",
        repo_url,
        branch,
        local_path,
    )
    
    # Log check update start
    activity_logger.log(
        action=ActivityAction.CHECK_UPDATE,
        repo_name=repo_name,
        branch=branch,
        status=ActivityStatus.SUCCESS,
        details="Checking for updates...",
        duration_ms=0,
    )
    
    try:
        # Update progress
        if task_id:
            task_manager.update_progress(task_id=task_id, message="Analyzing repository...")

        # NEW: Handle local_path mode - REUSE walk_and_process_files
        if local_path:
            logger.info(f"Local path mode: Processing {repo_url}")
            repo_path = PathlibPath(repo_url)
            
            if not repo_path.exists():
                raise ValueError(f"Local path does not exist: {repo_url}")
            
            if not repo_path.is_dir():
                raise ValueError(f"Local path is not a directory: {repo_url}")
            
            if task_id:
                task_manager.update_progress(
                    task_id=task_id, 
                    message=f"Processing local directory: {repo_name}...", 
                    delta=20
                )
            
            # 1. REUSE existing walker (Validates, Filters, Splits, Enriches)
            # CRITICAL: This method is SAFE, it does not delete files
            chunks = await ingestor.walk_and_process_files(
                repo_path=repo_path, 
                repo_name=repo_name, 
                branch="local",
                project_tag=project_tag
            )
            
            chunks_added = 0
            if chunks:
                if task_id:
                    task_manager.update_progress(
                        task_id=task_id, 
                        message=f"Embedding {len(chunks)} chunks...", 
                        delta=50
                    )
                
                # 2. Embed (Async) - Reusing service logic
                embedding_service = await ingestor._get_embedding_service()
                texts = [chunk["content"] for chunk in chunks]
                embeddings = await embedding_service.embed_texts(texts)
                
                if task_id:
                    task_manager.update_progress(
                        task_id=task_id, 
                        message=f"Storing {len(chunks)} chunks to vector database...", 
                        delta=30
                    )
                
                # 3. Store (Async)
                vector_service = await ingestor._get_vector_service()
                chunks_added = await vector_service.add_documents(
                    documents=chunks,
                    dense_vectors=embeddings["dense"],
                    sparse_vectors=embeddings["sparse"],
                )
            
            logger.info(
                f"✅ Local ingest complete: {ingestor._stats['files_processed']} files, "
                f"{chunks_added} chunks"
            )
            
            result = {
                "mode": "local_full",
                "files_processed": ingestor._stats["files_processed"],
                "chunks_added": chunks_added,
                "chunks_deleted": 0,
                "message": f"Local ingest: {chunks_added} chunks added from {repo_path}"
            }
        else:
            # Original flow: clone from Git and use smart incremental
            result = await ingestor.process_incremental(
                repo_url=repo_url,
                branch=branch,
                clone_url=clone_url,
                context_description=context_description,
                file_context_map=file_context_map,  # Phase 3.5.1
                project_tag=project_tag,  # Phase 3.7.3
            )
        
        # Calculate duration
        duration_ms = int((time.time() - start_time) * 1000)
        mode = result["mode"]
        
        logger.info(
            "Git ingestion completed: mode=%s, files=%d, +%d chunks, -%d chunks",
            mode,
            result["files_processed"],
            result["chunks_added"],
            result["chunks_deleted"],
        )
        
        # Map mode to action
        action_map = {
            "full": ActivityAction.INGEST_FULL,
            "incremental": ActivityAction.INGEST_INCREMENTAL,
            "skipped": ActivityAction.INGEST_SKIPPED,
        }
        action = action_map.get(mode, ActivityAction.ERROR)
        
        # Build details message
        if mode == "skipped":
            details = "No changes detected (same commit hash)"
        else:
            details = f"Processed {result['files_processed']} files, +{result['chunks_added']} chunks, -{result['chunks_deleted']} chunks"
        
        # Log success
        activity_logger.log(
            action=action,
            repo_name=repo_name,
            branch=branch,
            status=ActivityStatus.SUCCESS,
            details=details,
            duration_ms=duration_ms,
        )
        
        response = {
            "task_id": task_id or ingestor.task_id,
            "status": "completed",
            "repo_name": repo_name,
            "branch": branch,
            **result,  # Include mode, files_processed, chunks_added, chunks_deleted, message
        }

        # Update Task Status to COMPLETED
        if task_id:
            task_manager.complete_task(
                task_id=task_id,
                message=details,
                result=response
            )
        
        return response
    
    except Exception as e:
        # Calculate duration
        duration_ms = int((time.time() - start_time) * 1000)
        
        logger.error("Git ingestion failed: %s", str(e))
        
        # Log failure
        activity_logger.log(
            action=ActivityAction.ERROR,
            repo_name=repo_name,
            branch=branch,
            status=ActivityStatus.FAILED,
            details=f"Error: {str(e)}",
            duration_ms=duration_ms,
        )
        
        error_msg = str(e)
        
        # Update Task Status to FAILED
        if task_id:
            task_manager.fail_task(
                task_id=task_id,
                error=error_msg,
                message="Ingestion failed"
            )

        return {
            "task_id": task_id or ingestor.task_id,
            "status": "failed",
            "repo_name": repo_name,
            "branch": branch,
            "error": error_msg,
        }

