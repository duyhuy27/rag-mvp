#!/usr/bin/env python3
"""
Test Chunking Script - Visual Testing Tool for Code Splitting.

This standalone script allows developers to visually inspect how the
GitIngestor's code-aware chunking splits a code file.

SPECIAL FEATURE: Deep Context Aware Dart/Flutter chunking with custom separators.

Usage:
    python scripts/test_chunking.py <path_to_code_file>
    
Example:
    python scripts/test_chunking.py ./app/services/vector_store.py
    python scripts/test_chunking.py ~/projects/flutter-app/lib/main.dart

Output:
    Displays each chunk with clear separators, showing:
    - Chunk number and total chunks
    - Character count
    - Content preview
    
This is crucial for verifying that:
- Functions aren't split in the middle
- Widget trees (Flutter) remain intact
- Context is properly preserved
"""

import sys
from pathlib import Path
from typing import Dict, List, Optional

# Add parent directory to path for imports when running standalone
sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain.text_splitter import Language, RecursiveCharacterTextSplitter


# ==================================
# Configuration (matching GitIngestor)
# ==================================
CHUNK_SIZE = 2000
CHUNK_OVERLAP = 200


# ==================================
# Deep Context Aware Dart Separators
# ==================================
# Custom separators optimized for Flutter/Dart code structure.
# Ordered from largest semantic units (classes) to smallest (characters).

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


# Language mapping (same as GitIngestor - without DART)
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

# Important config files (use regular text splitter)
IMPORTANT_CONFIG_FILES = {
    "pubspec.yaml",
    "AndroidManifest.xml",
    "Info.plist",
    "Podfile",
    "build.gradle",
    "build.gradle.kts",
    "Package.swift",
    "Cargo.toml",
    "go.mod",
    "package.json",
    "requirements.txt",
    "pyproject.toml",
}


def get_splitter(file_path: Path) -> RecursiveCharacterTextSplitter:
    """Get the appropriate text splitter for a file."""
    file_name = file_path.name
    extension = file_path.suffix.lower()
    
    # === DART SPECIAL HANDLING ===
    if extension == ".dart":
        print(f"🎯 Using DART custom splitter (Deep Context Aware) for: {file_name}")
        print(f"   Separators: {len(DART_SEPARATORS)} custom patterns for Flutter/Dart")
        return RecursiveCharacterTextSplitter(
            separators=DART_SEPARATORS,
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            length_function=len,
            is_separator_regex=False,
        )
    
    # Config files use regular text splitter
    if file_name in IMPORTANT_CONFIG_FILES:
        print(f"📋 Using TEXT splitter for config file: {file_name}")
        return RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            length_function=len,
        )
    
    # Code files use language-aware splitter
    if extension in LANGUAGE_MAPPING:
        language = LANGUAGE_MAPPING[extension]
        print(f"🔧 Using {language.value.upper()} splitter for: {file_name}")
        return RecursiveCharacterTextSplitter.from_language(
            language=language,
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
        )
    
    # Default text splitter
    print(f"📝 Using default TEXT splitter for: {file_name}")
    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len,
    )


def detect_language(file_path: Path) -> str:
    """Detect programming language from file extension."""
    extension = file_path.suffix.lower()
    language_names = {
        ".dart": "Dart/Flutter",
        ".kt": "Kotlin",
        ".java": "Java",
        ".swift": "Swift",
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "JavaScript/React",
        ".ts": "TypeScript",
        ".tsx": "TypeScript/React",
        ".go": "Go",
        ".rs": "Rust",
        ".rb": "Ruby",
        ".php": "PHP",
        ".c": "C",
        ".cpp": "C++",
        ".cs": "C#",
        ".scala": "Scala",
        ".yaml": "YAML",
        ".yml": "YAML",
        ".json": "JSON",
        ".xml": "XML",
        ".md": "Markdown",
        ".html": "HTML",
        ".css": "CSS",
    }
    return language_names.get(extension, "Unknown")


def detect_dart_type(file_path: Path, content: str) -> str:
    """Detect Dart file type for metadata."""
    file_name = file_path.name.lower()
    
    if file_name.endswith("_test.dart"):
        return "test"
    
    if "StatelessWidget" in content or "StatefulWidget" in content:
        return "widget"
    
    if "ChangeNotifier" in content or "Cubit" in content or "Bloc" in content:
        return "controller"
    
    if file_name.endswith("_model.dart") or ("class " in content and "toJson" in content):
        return "model"
    
    if "Screen" in file_name or "Page" in file_name:
        return "widget"
    
    return "code"


def print_separator(char: str = "=", width: int = 80) -> None:
    """Print a separator line."""
    print(char * width)


def print_chunk(index: int, total: int, content: str) -> None:
    """Print a single chunk with formatting."""
    print_separator("=")
    print(f"📦 CHUNK {index + 1} of {total}")
    print(f"   Characters: {len(content)}")
    print_separator("-")
    
    # Print content with line numbers for reference
    lines = content.split("\n")
    for i, line in enumerate(lines, 1):
        # Truncate very long lines for readability
        display_line = line[:100] + "..." if len(line) > 100 else line
        print(f"  {i:3d} | {display_line}")
    
    print()


def analyze_chunks(chunks: List[str], file_path: Path, content: str) -> None:
    """Analyze and print statistics about the chunks."""
    print_separator("*")
    print("📊 CHUNKING ANALYSIS")
    print_separator("*")
    
    total_chars = sum(len(c) for c in chunks)
    avg_chars = total_chars // len(chunks) if chunks else 0
    language = detect_language(file_path)
    
    print(f"   File: {file_path.name}")
    print(f"   Language: {language}")
    
    # Dart-specific info
    if language == "Dart/Flutter":
        dart_type = detect_dart_type(file_path, content)
        print(f"   Dart Type: {dart_type}")
    
    print(f"   Total chunks: {len(chunks)}")
    print(f"   Total characters: {total_chars:,}")
    print(f"   Average chunk size: {avg_chars:,}")
    print(f"   Config: chunk_size={CHUNK_SIZE}, overlap={CHUNK_OVERLAP}")
    print()
    
    # Check for potential issues
    issues = []
    for i, chunk in enumerate(chunks):
        # Check for unbalanced braces (might indicate bad split)
        open_braces = chunk.count("{")
        close_braces = chunk.count("}")
        if abs(open_braces - close_braces) > 3:
            issues.append(f"Chunk {i + 1}: Unbalanced braces ({open_braces} open, {close_braces} close)")
        
        # Check for unbalanced parentheses
        open_parens = chunk.count("(")
        close_parens = chunk.count(")")
        if abs(open_parens - close_parens) > 5:
            issues.append(f"Chunk {i + 1}: Unbalanced parentheses ({open_parens} open, {close_parens} close)")
    
    if issues:
        print("⚠️  POTENTIAL ISSUES DETECTED:")
        for issue in issues:
            print(f"   - {issue}")
        print()
    else:
        print("✅ No obvious chunking issues detected")
        print()
    
    # Dart-specific analysis
    if detect_language(file_path) == "Dart/Flutter":
        print("🎯 DART/FLUTTER CHUNK ANALYSIS:")
        widget_builds = sum(1 for c in chunks if "Widget build(" in c)
        classes = sum(1 for c in chunks if "\nclass " in c or c.startswith("class "))
        overrides = sum(1 for c in chunks if "@override" in c)
        
        print(f"   Widget build methods found: {widget_builds}")
        print(f"   Class definitions found: {classes}")
        print(f"   Override annotations found: {overrides}")
        print()


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: python scripts/test_chunking.py <path_to_code_file>")
        print()
        print("Examples:")
        print("  python scripts/test_chunking.py ./app/services/vector_store.py")
        print("  python scripts/test_chunking.py ~/projects/flutter-app/lib/main.dart")
        print("  python scripts/test_chunking.py /path/to/MyWidget.kt")
        print()
        print("Supported languages:")
        print("  🎯 Dart/Flutter (.dart) - Deep Context Aware splitting")
        print("  📱 Kotlin (.kt), Java (.java), Swift (.swift)")
        print("  🌐 Python (.py), JavaScript (.js/.jsx), TypeScript (.ts/.tsx)")
        print("  ⚙️  Go (.go), Rust (.rs), C/C++ (.c/.cpp/.h)")
        sys.exit(1)
    
    file_path = Path(sys.argv[1]).resolve()
    
    if not file_path.exists():
        print(f"❌ Error: File not found: {file_path}")
        sys.exit(1)
    
    if not file_path.is_file():
        print(f"❌ Error: Not a file: {file_path}")
        sys.exit(1)
    
    print()
    print_separator("*")
    print("🔍 CODE CHUNKING VISUAL TEST")
    print_separator("*")
    print(f"   Input file: {file_path}")
    print(f"   File size: {file_path.stat().st_size:,} bytes")
    print()
    
    # Read file content
    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        print(f"❌ Error reading file: {e}")
        sys.exit(1)
    
    if not content.strip():
        print("❌ Error: File is empty")
        sys.exit(1)
    
    print(f"   Original content: {len(content):,} characters")
    print()
    
    # Get appropriate splitter
    splitter = get_splitter(file_path)
    
    # Split content
    print()
    print("⏳ Splitting content...")
    chunks = splitter.split_text(content)
    print(f"✅ Created {len(chunks)} chunks")
    print()
    
    # Print analysis
    analyze_chunks(chunks, file_path, content)
    
    # Print each chunk
    print("📜 CHUNK CONTENTS:")
    print()
    for i, chunk in enumerate(chunks):
        print_chunk(i, len(chunks), chunk)
    
    print_separator("=")
    print("✅ Chunking test complete!")
    print()


if __name__ == "__main__":
    main()
