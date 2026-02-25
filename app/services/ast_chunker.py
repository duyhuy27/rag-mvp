"""
AST-Based Code Chunker Service.

Chunks code by AST boundaries (functions, classes, methods) instead of
character-based splitting. Respects code structure to prevent mid-function splits.

Phase 4 (Week 2): AST-aware chunking with timeout and fallback.
"""

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from tree_sitter import Node
from tree_sitter_language_pack import get_language, get_parser

from app.services.code_parser import CodeParser

logger = logging.getLogger(__name__)


@dataclass
class CodeChunk:
    """
    A chunk of code extracted by AST boundaries.
    
    Attributes:
        content: The actual code text.
        line_start: Starting line number (1-indexed).
        line_end: Ending line number (inclusive).
        chunk_type: Type of chunk ("function", "class", "method", "paragraph").
        function_name: Name of the function/method (if applicable).
        ast_node_type: Tree-sitter node type (e.g., "function_declaration").
    """
    content: str
    line_start: int
    line_end: int
    chunk_type: str
    function_name: Optional[str] = None
    ast_node_type: Optional[str] = None


class ASTChunker:
    """
    Chunk code by AST boundaries instead of character count.
    
    Uses Tree-sitter to parse code and extract complete functions/classes/methods.
    Falls back to character-based chunking for non-code files or parsing failures.
    """
    
    def __init__(
        self,
        code_parser: Optional[CodeParser] = None,
        max_chunk_size: int = 1500,
        timeout_seconds: float = 2.0,
    ):
        """
        Initialize the AST chunker.
        
        Args:
            code_parser: CodeParser instance (if None, creates new one).
            max_chunk_size: Maximum characters per chunk (for sub-chunking large functions).
            timeout_seconds: Timeout for AST parsing (prevents hanging on huge files).
        """
        self.parser = code_parser or CodeParser()
        self.max_chunk_size = max_chunk_size
        self.timeout_seconds = timeout_seconds
        
        # Supported file extensions for AST parsing
        self.ast_supported_extensions = {
            ".dart", ".kt", ".java", ".swift", ".py", ".js", ".ts", ".tsx",
            ".go", ".rs", ".c", ".cpp", ".h", ".hpp"
        }
    
    async def chunk_by_ast(
        self,
        content: str,
        language: str,
        file_path: str,
    ) -> List[Dict[str, Any]]:
        """
        Chunk code by AST boundaries (functions, classes, methods).
        
        CRITICAL: Includes timeout (2s) and exception handling to prevent crashes.
        
        Args:
            content: The source code text.
            language: Language detected (e.g., "dart", "python", "javascript").
            file_path: Path to the source file.
        
        Returns:
            List of chunk dicts with keys: content, line_start, line_end,
            chunk_type, function_name, ast_node_type.
        
        Raises:
            asyncio.TimeoutError: If parsing takes longer than timeout_seconds.
            SyntaxError: If code has syntax errors.
        """
        extension = Path(file_path).suffix.lower()
        
        # Check if AST parsing is supported for this file type
        if extension not in self.ast_supported_extensions:
            logger.debug(
                f"File extension {extension} not supported for AST parsing. "
                f"Using character-based fallback."
            )
            return self._character_chunk(content)
        
        try:
            # Run AST parsing with timeout (Python 3.10 compatible)
            chunks = await asyncio.wait_for(
                asyncio.to_thread(
                    self._parse_and_chunk,
                    content,
                    language,
                    file_path,
                ),
                timeout=self.timeout_seconds,
            )
            
            logger.debug(
                f"AST chunking successful: {len(chunks)} chunks extracted from {file_path}"
            )
            return chunks
        
        except asyncio.TimeoutError:
            logger.warning(
                f"⏱️ AST parsing timeout for {file_path} (>{self.timeout_seconds}s). "
                f"Falling back to character chunking."
            )
            raise
        
        except SyntaxError as e:
            logger.warning(
                f"⚠️ Syntax error in {file_path}: {e}. "
                f"Using character chunking (file may have compile errors)."
            )
            raise
        
        except Exception as e:
            logger.error(
                f"❌ AST chunking failed for {file_path}: {e}. "
                f"Falling back to character chunking."
            )
            raise
    
    def _parse_and_chunk(
        self,
        content: str,
        language: str,
        file_path: str,
    ) -> List[Dict[str, Any]]:
        """
        Parse code and extract chunks by AST boundaries.
        
        This method runs in a thread pool to avoid blocking the event loop.
        
        Args:
            content: Source code text.
            language: Detected language.
            file_path: File path.
        
        Returns:
            List of chunk dictionaries.
        """
        chunks = []
        
        # Language-specific parsing
        extension = Path(file_path).suffix.lower()
        
        if extension == ".dart":
            chunks = self._chunk_dart(content, file_path)
        elif extension in [".kt", ".java"]:
            chunks = self._chunk_kotlin_java(content, file_path, language)
        elif extension in [".py", ".js", ".ts", ".tsx", ".go", ".rs"]:
            chunks = self._chunk_generic(content, file_path, language)
        else:
            # Fallback to character chunking for unsupported languages
            return self._character_chunk(content)
        
        # Sub-chunk large functions (>max_chunk_size)
        final_chunks = []
        for chunk in chunks:
            if len(chunk["content"]) > self.max_chunk_size:
                sub_chunks = self._sub_chunk_large_function(chunk)
                final_chunks.extend(sub_chunks)
            else:
                final_chunks.append(chunk)
        
        return final_chunks
    
    def _chunk_dart(self, content: str, file_path: str) -> List[Dict[str, Any]]:
        """
        Chunk Dart code by methods/functions.
        
        Uses CodeParser to extract method boundaries.
        """
        try:
            # Use CodeParser to extract methods
            parse_result = self.parser.parse_dart_file(content, str(file_path))
            
            if not parse_result or not parse_result.methods:
                # No methods found, return entire file as one chunk
                return [{
                    "content": content,
                    "line_start": 1,
                    "line_end": content.count('\n') + 1,
                    "chunk_type": "file",
                    "function_name": None,
                    "ast_node_type": "file",
                }]
            
            chunks = []
            lines = content.splitlines(keepends=True)
            
            # Sort methods by line number
            methods = sorted(parse_result.methods, key=lambda m: m.line)
            
            # Extract each method's content
            for i, method in enumerate(methods):
                start_line = method.line - 1  # Convert to 0-indexed
                
                # Find end line (start of next method or end of file)
                if i + 1 < len(methods):
                    end_line = methods[i + 1].line - 2  # Line before next method
                else:
                    end_line = len(lines) - 1
                
                # Extract method content
                method_content = "".join(lines[start_line:end_line + 1])
                
                chunks.append({
                    "content": method_content.strip(),
                    "line_start": start_line + 1,  # Convert back to 1-indexed
                    "line_end": end_line + 1,
                    "chunk_type": "method",
                    "function_name": method.name,
                    "ast_node_type": "method_declaration",
                })
            
            return chunks
        
        except Exception as e:
            logger.warning(f"Dart AST parsing failed for {file_path}: {e}")
            return self._character_chunk(content)
    
    def _chunk_kotlin_java(
        self,
        content: str,
        file_path: str,
        language: str,
    ) -> List[Dict[str, Any]]:
        """
        Chunk Kotlin/Java code by methods.
        
        Uses CodeParser for Kotlin, Tree-sitter directly for Java.
        """
        try:
            if language == "kotlin":
                parse_result = self.parser.parse_kotlin_file(content, str(file_path))
            else:
                # For Java, use generic chunking with Java parser
                return self._chunk_generic(content, file_path, "java")
            
            if not parse_result or not parse_result.methods:
                return [{
                    "content": content,
                    "line_start": 1,
                    "line_end": content.count('\n') + 1,
                    "chunk_type": "file",
                    "function_name": None,
                    "ast_node_type": "file",
                }]
            
            chunks = []
            lines = content.splitlines(keepends=True)
            methods = sorted(parse_result.methods, key=lambda m: m.line)
            
            for i, method in enumerate(methods):
                start_line = method.line - 1
                
                if i + 1 < len(methods):
                    end_line = methods[i + 1].line - 2
                else:
                    end_line = len(lines) - 1
                
                method_content = "".join(lines[start_line:end_line + 1])
                
                chunks.append({
                    "content": method_content.strip(),
                    "line_start": start_line + 1,
                    "line_end": end_line + 1,
                    "chunk_type": "method",
                    "function_name": method.name,
                    "ast_node_type": "method_declaration",
                })
            
            return chunks
        
        except Exception as e:
            logger.warning(f"Kotlin/Java AST parsing failed for {file_path}: {e}")
            return self._character_chunk(content)
    
    def _chunk_generic(
        self,
        content: str,
        file_path: str,
        language: str,
    ) -> List[Dict[str, Any]]:
        """
        Generic AST chunking using Tree-sitter for any supported language.
        
        Extracts function/method nodes and chunks by their boundaries.
        """
        try:
            parser = get_parser(language)
            tree = parser.parse(bytes(content, "utf8"))
            root_node = tree.root_node
            
            # Find all function/method nodes
            function_nodes = self._find_function_nodes(root_node, language)
            
            if not function_nodes:
                # No functions found, return entire file
                return [{
                    "content": content,
                    "line_start": 1,
                    "line_end": content.count('\n') + 1,
                    "chunk_type": "file",
                    "function_name": None,
                    "ast_node_type": "file",
                }]
            
            chunks = []
            for node in function_nodes:
                start_line = node.start_point[0] + 1  # Tree-sitter is 0-indexed
                end_line = node.end_point[0] + 1
                
                # Extract function name
                function_name = self._extract_function_name(node, content, language)
                
                # Extract content
                func_content = content[node.start_byte:node.end_byte]
                
                chunks.append({
                    "content": func_content.strip(),
                    "line_start": start_line,
                    "line_end": end_line,
                    "chunk_type": "function",
                    "function_name": function_name,
                    "ast_node_type": node.type,
                })
            
            return chunks
        
        except Exception as e:
            logger.warning(f"Generic AST parsing failed for {file_path} ({language}): {e}")
            return self._character_chunk(content)
    
    def _find_function_nodes(self, node: Node, language: str) -> List[Node]:
        """
        Recursively find all function/method declaration nodes.
        
        Args:
            node: Root AST node.
            language: Programming language.
        
        Returns:
            List of function/method nodes.
        """
        function_types = {
            "python": ["function_definition", "async_function_definition"],
            "javascript": ["function_declaration", "method_definition", "arrow_function"],
            "typescript": ["function_declaration", "method_definition", "arrow_function"],
            "go": ["function_declaration", "method_declaration"],
            "rust": ["function_item", "impl_item"],
        }
        
        target_types = function_types.get(language, ["function_declaration"])
        
        functions = []
        
        def traverse(n: Node):
            if n.type in target_types:
                functions.append(n)
            for child in n.children:
                traverse(child)
        
        traverse(node)
        return functions
    
    def _extract_function_name(self, node: Node, content: str, language: str) -> Optional[str]:
        """
        Extract function name from AST node.
        
        Args:
            node: Function AST node.
            content: Source code text.
            language: Programming language.
        
        Returns:
            Function name or None.
        """
        # Look for identifier child node
        for child in node.children:
            if child.type == "identifier":
                return content[child.start_byte:child.end_byte]
        
        return None
    
    def _sub_chunk_large_function(self, chunk: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Sub-chunk a large function by logical blocks (if/while/for statements).
        
        If a function is too large (>max_chunk_size), split it by statement boundaries.
        
        Args:
            chunk: Original large chunk.
        
        Returns:
            List of smaller chunks.
        """
        content = chunk["content"]
        
        # Simple heuristic: split by paragraphs (double newlines)
        paragraphs = content.split("\n\n")
        
        sub_chunks = []
        current_chunk = ""
        current_start_line = chunk["line_start"]
        
        for para in paragraphs:
            if len(current_chunk) + len(para) > self.max_chunk_size and current_chunk:
                # Save current chunk
                sub_chunks.append({
                    "content": current_chunk.strip(),
                    "line_start": current_start_line,
                    "line_end": current_start_line + current_chunk.count('\n'),
                    "chunk_type": f"{chunk['chunk_type']}_part",
                    "function_name": chunk.get("function_name"),
                    "ast_node_type": chunk.get("ast_node_type"),
                })
                
                current_chunk = para
                current_start_line += current_chunk.count('\n')
            else:
                current_chunk += "\n\n" + para if current_chunk else para
        
        # Add remaining chunk
        if current_chunk:
            sub_chunks.append({
                "content": current_chunk.strip(),
                "line_start": current_start_line,
                "line_end": chunk["line_end"],
                "chunk_type": f"{chunk['chunk_type']}_part",
                "function_name": chunk.get("function_name"),
                "ast_node_type": chunk.get("ast_node_type"),
            })
        
        return sub_chunks if sub_chunks else [chunk]
    
    def _character_chunk(self, content: str) -> List[Dict[str, Any]]:
        """
        Fallback: Character-based chunking for non-code files or parsing failures.
        
        Splits by max_chunk_size with some overlap.
        
        Args:
            content: Text content.
        
        Returns:
            List of character-based chunks.
        """
        chunk_size = self.max_chunk_size
        overlap = 200  # Character overlap between chunks
        
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(content):
            end = start + chunk_size
            chunk_text = content[start:end]
            
            chunks.append({
                "content": chunk_text,
                "line_start": content[:start].count('\n') + 1,
                "line_end": content[:end].count('\n') + 1,
                "chunk_type": "paragraph",
                "function_name": None,
                "ast_node_type": "text",
            })
            
            start = end - overlap
            chunk_index += 1
        
        return chunks
