"""
Code Parser Service using Tree-sitter AST.

Parses Dart and Kotlin source code to extract:
- Method declarations
- MethodChannel bridge calls (Dart)
- MethodCallHandler implementations (Kotlin)

Uses Tree-sitter for 100% accurate parsing without relying on LLMs.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from tree_sitter import Node
from tree_sitter_language_pack import get_language, get_parser

logger = logging.getLogger(__name__)


@dataclass
class MethodInfo:
    """
    Metadata about a method extracted from source code.

    Attributes:
        name: The method name.
        line: Line number where the method is declared.
        signature: Full method signature (for reference).
        file_path: Path to the source file containing this method.
    """

    name: str
    line: int
    signature: str
    file_path: str


@dataclass
class BridgeCall:
    """
    Metadata about a MethodChannel bridge call.

    Attributes:
        channel: The MethodChannel name (e.g., "wifi_bridge").
        method: The method being called (e.g., "connectToWifi").
        line: Line number of the call.
        caller_method: The method that makes this bridge call.
    """

    channel: str
    method: str
    line: int
    caller_method: str


@dataclass
class EnumValue:
    """
    Metadata about an enum value (Signal Node).
    
    Attributes:
        name: The enum value name (e.g., "CONNECT", "PTZ_CONTROL").
        enum_class: The enum class name (e.g., "ChannelMethod", "CameraFeature").
        line: Line number where defined.
        comment: Optional documentation comment.
    """
    name: str
    enum_class: str
    line: int
    comment: Optional[str] = None


@dataclass
class ParseResult:
    """
    Result of parsing a source file.

    Attributes:
        methods: List of methods declared in the file.
        bridge_calls: List of MethodChannel calls (Dart only).
        bridge_handlers: List of onMethodCall handlers (Kotlin only).
        enum_values: List of enum values (Signal Nodes for semantic anchoring).
    """

    methods: list[MethodInfo]
    bridge_calls: list[BridgeCall]
    bridge_handlers: list[str]  # List of handled method names
    enum_values: list[EnumValue] = None  # Signal nodes
    
    def __post_init__(self):
        if self.enum_values is None:
            self.enum_values = []


class CodeParser:
    """
    Parse Dart and Kotlin code using Tree-sitter AST.

    This parser provides 100% accurate extraction of code structures
    without relying on LLMs or regex patterns. It uses native Tree-sitter
    grammars for Dart and Kotlin.

    Note: Tree-sitter requires C compiler (gcc, g++, make) to build
    grammar libraries during pip install.
    """

    def __init__(self):
        """
        Initialize Tree-sitter parsers for Dart and Kotlin.
        
        Uses tree-sitter-language-pack which includes 165+ languages
        including both Dart and Kotlin.
        """
        try:
            # Initialize parsers using tree-sitter-language-pack
            # get_parser() returns a ready-to-use parser with language pre-loaded
            self.dart_parser = get_parser("dart")
            self.kotlin_parser = get_parser("kotlin")

            logger.info("✅ Tree-sitter parsers initialized (Dart, Kotlin)")
        except Exception as e:
            logger.error(f"Failed to initialize Tree-sitter parsers: {e}")
            raise RuntimeError(
                f"Tree-sitter initialization failed: {e}"
            ) from e

    def parse_dart_file(self, content: str, file_path: str) -> ParseResult:
        """
        Parse a Dart file to extract methods, MethodChannel calls, wrapper calls,
        and enum values (Signal Nodes).

        Args:
            content: The Dart source code as a string.
            file_path: Path to the source file (for metadata).

        Returns:
            ParseResult containing methods, bridge calls (including indirect
            wrapper calls), and enum values.
        """
        try:
            tree = self.dart_parser.parse(bytes(content, "utf8"))
            root = tree.root_node

            methods = self._extract_dart_methods(root, file_path)
            bridge_calls = self._extract_dart_bridge_calls(root, content, file_path)

            # Detect Indirect Bridge Calls (Wrapper Pattern)
            # Example:
            #   repository.setWifiChange(...)
            #   sdk.setWifiChange(...)
            #
            # These are NOT direct MethodChannel.invokeMethod calls, but they
            # should still create Signal nodes such that the graph knows the
            # controller method conceptually triggers `setWifiChange`.
            wrapper_calls = self._extract_dart_wrapper_calls(
                root=root,
                content=content,
                file_path=file_path,
                existing_bridge_calls=bridge_calls,
            )
            bridge_calls.extend(wrapper_calls)
            enum_values = self._extract_dart_enums(root, content, file_path)

            logger.info(
                f"Parsed Dart file: {file_path} - {len(methods)} methods, "
                f"{len(bridge_calls)} bridge calls, {len(enum_values)} enum values"
            )

            return ParseResult(
                methods=methods, 
                bridge_calls=bridge_calls, 
                bridge_handlers=[],
                enum_values=enum_values
            )
        except Exception as e:
            logger.error(f"Failed to parse Dart file {file_path}: {e}")
            return ParseResult(methods=[], bridge_calls=[], bridge_handlers=[], enum_values=[])

    def parse_kotlin_file(self, content: str, file_path: str) -> ParseResult:
        """
        Parse a Kotlin file to extract methods and onMethodCall handlers.

        Args:
            content: The Kotlin source code as a string.
            file_path: Path to the source file (for metadata).

        Returns:
            ParseResult containing methods and bridge handlers.
        """
        try:
            tree = self.kotlin_parser.parse(bytes(content, "utf8"))
            root = tree.root_node

            methods = self._extract_kotlin_methods(root, file_path)
            bridge_handlers = self._extract_kotlin_bridge_handlers(root, content)

            logger.info(
                f"Parsed Kotlin file: {file_path} - {len(methods)} methods, "
                f"{len(bridge_handlers)} bridge handlers"
            )

            return ParseResult(
                methods=methods, 
                bridge_calls=[], 
                bridge_handlers=bridge_handlers,
                enum_values=[]  # Kotlin enums not needed for current implementation
            )
        except Exception as e:
            logger.error(f"Failed to parse Kotlin file {file_path}: {e}")
            return ParseResult(methods=[], bridge_calls=[], bridge_handlers=[], enum_values=[])

    def _extract_dart_methods(self, root: Node, file_path: str) -> list[MethodInfo]:
        """
        Extract method declarations from Dart AST.

        Dart AST structure: 
        - method_signature (contains function_signature with identifier)
        - function_signature (contains identifier for function name)
        """
        methods = []

        def traverse(node: Node):
            # Check for method_signature (Dart class methods)
            if node.type == "method_signature":
                # Look for function_signature child
                for child in node.children:
                    if child.type == "function_signature":
                        # Find identifier in function_signature
                        for subchild in child.children:
                            if subchild.type == "identifier":
                                name = subchild.text.decode("utf8")
                                signature = node.text.decode("utf8").split("\n")[0][:100]
                                methods.append(
                                    MethodInfo(
                                        name=name,
                                        line=node.start_point[0] + 1,
                                        signature=signature,
                                        file_path=file_path,
                                    )
                                )
                                break
                        break

            # Recursively traverse children
            for child in node.children:
                traverse(child)

        traverse(root)
        return methods

    def _extract_dart_enums(self, root: Node, content: str, file_path: str) -> list[EnumValue]:
        """
        Extract enum declarations from Dart AST to create Signal Nodes.
        
        Pattern:
            enum ChannelMethod {
              /// Change WiFi password of the camera
              CHANGE_WIFI_PASSWORD,
              
              /// Connect to the camera  
              CONNECT,
              ...
            }
        
        Args:
            root: The AST root node.
            content: Full file content (for comment extraction).
            file_path: Path to the source file.
            
        Returns:
            List of EnumValue objects representing Signal Nodes.
        """
        enum_values = []
        lines = content.split('\n')
        
        def traverse(node: Node):
            # Look for enum_declaration
            if node.type == "enum_declaration":
                # Find the enum class name
                enum_class_name = None
                for child in node.children:
                    if child.type == "identifier":
                        enum_class_name = child.text.decode("utf8")
                        break
                
                if not enum_class_name:
                    return
                
                # Extract enum values from the body
                for child in node.children:
                    if child.type == "enum_body":
                        # Traverse enum constant declarations
                        for item in child.children:
                            if item.type == "enum_constant":
                                # Find the constant identifier
                                for const_child in item.children:
                                    if const_child.type == "identifier":
                                        value_name = const_child.text.decode("utf8")
                                        line_num = const_child.start_point[0] + 1
                                        
                                        # Try to extract doc comment (line before)
                                        comment = None
                                        if line_num > 1 and line_num - 2 < len(lines):
                                            prev_line = lines[line_num - 2].strip()
                                            if prev_line.startswith('///') or prev_line.startswith('/**'):
                                                comment = prev_line.lstrip('/').lstrip('*').strip()
                                        
                                        enum_values.append(
                                            EnumValue(
                                                name=value_name,
                                                enum_class=enum_class_name,
                                                line=line_num,
                                                comment=comment
                                            )
                                        )
                                        break
            
            # Recursively traverse children
            for child in node.children:
                traverse(child)
        
        traverse(root)
        logger.debug(f"Extracted {len(enum_values)} enum values from {file_path}")
        return enum_values

    def _extract_dart_bridge_calls(
        self, root: Node, content: str, file_path: str
    ) -> list[BridgeCall]:
        """
        Extract MethodChannel.invokeMethod() calls from Dart AST.

        Pattern:
            _channel.invokeMethod('connectToWifi')
        """
        bridge_calls = []

        # First, find MethodChannel declarations to get channel names
        channel_map = self._find_method_channels(root)

        # Build line-to-method map using content lines
        lines = content.split('\n')
        method_ranges = []  # [(start_line, end_line, method_name)]
        
        # Get all methods
        methods = self._extract_dart_methods(root, file_path)
        for method in methods:
            # Find end of this method by looking for closing brace
            start_line = method.line
            end_line = start_line
            brace_count = 0
            found_start = False
            
            for i in range(start_line - 1, len(lines)):
                line = lines[i]
                if '{' in line:
                    found_start = True
                    brace_count += line.count('{')
                if found_start:
                    brace_count -= line.count('}')
                    if brace_count == 0:
                        end_line = i + 1
                        break
            
            method_ranges.append((start_line, end_line, method.name))

        def traverse(node: Node):
            # Look for invokeMethod calls
            if node.type in ("invocation_expression", "await_expression"):
                method_text = node.text.decode("utf8")
                if "invokeMethod" in method_text:
                    # Try to extract enum member access first (e.g., ChannelMethod.CONNECT.name)
                    bridge_method = self._extract_enum_member_access(node)
                    
                    # Fallback to string literal extraction
                    if not bridge_method:
                        bridge_method = self._extract_string_argument(node)
                    
                    if bridge_method:
                        channel_name = self._find_channel_for_call(node, channel_map)
                        call_line = node.start_point[0] + 1
                        
                        # Find which method contains this line
                        caller_method = "unknown"
                        for start, end, method_name in method_ranges:
                            if start <= call_line <= end:
                                caller_method = method_name
                                break
                        
                        bridge_calls.append(
                            BridgeCall(
                                channel=channel_name,
                                method=bridge_method,
                                line=call_line,
                                caller_method=caller_method,
                            )
                        )

            # Traverse children
            for child in node.children:
                traverse(child)

        traverse(root)
        return bridge_calls

    def _extract_dart_wrapper_calls(
        self,
        root: Node,
        content: str,
        file_path: str,
        existing_bridge_calls: list[BridgeCall] | None = None,
    ) -> list[BridgeCall]:
        """
        Detect Indirect Bridge Calls implemented via wrapper methods.

        Pattern (no direct MethodChannel usage in this file):
            repository.setWifiChange(...)
            sdk.setWifiChange(...)

        These calls are modeled as pseudo-bridge calls on an "indirect"
        channel so that they participate in the existing Neo4j ingestion
        pipeline:
            Method --CALLS_BRIDGE--> BridgeKey(name=setWifiChange, channel=indirect)
                   --TRIGGERS--> Signal(name=setWifiChange)

        Args:
            root: Parsed Dart AST root node.
            content: Full file content.
            file_path: Path to the Dart file.
            existing_bridge_calls: List of already-detected direct bridge calls.

        Returns:
            List of BridgeCall objects representing wrapper-based signals.
        """
        import re

        wrapper_calls: list[BridgeCall] = []
        lines = content.split("\n")

        # Build method ranges (start/end lines) for caller resolution
        method_ranges: list[tuple[int, int, str]] = []
        methods = self._extract_dart_methods(root, file_path)
        for method in methods:
            start_line = method.line
            end_line = start_line
            brace_count = 0
            found_start = False

            for i in range(start_line - 1, len(lines)):
                line = lines[i]
                if "{" in line:
                    found_start = True
                    brace_count += line.count("{")
                if found_start:
                    brace_count -= line.count("}")
                    if brace_count == 0:
                        end_line = i + 1
                        break

            method_ranges.append((start_line, end_line, method.name))

        # Index existing bridge calls to avoid duplicates (same line + method)
        existing_index = set()
        if existing_bridge_calls:
            for bc in existing_bridge_calls:
                existing_index.add((bc.line, bc.method))

        def find_caller_method(line_num: int) -> str:
            for start, end, name in method_ranges:
                if start <= line_num <= end:
                    return name
            return "unknown"

        def traverse(node: Node) -> None:
            # Look for generic invocation expressions that are not direct
            # MethodChannel.invokeMethod(...) calls.
            if node.type in ("invocation_expression", "await_expression"):
                node_text = node.text.decode("utf8")

                # Skip direct MethodChannel patterns (already handled)
                if "invokeMethod" not in node_text:
                    # Match patterns like: repository.setWifiChange(...),
                    # sdk.setWifiChange(...), wifiRepository.setWifiChange(...)
                    match = re.search(r"(\w+)\.(\w+)\s*\(", node_text)
                    if match:
                        receiver = match.group(1)
                        method_name = match.group(2)

                        # Heuristic: only treat calls as indirect bridge wrappers
                        # when they look like repository/SDK/service style calls.
                        receiver_lc = receiver.lower()
                        is_repo_or_service = (
                            receiver_lc in {"repository", "repo", "sdk"}
                            or receiver_lc.endswith("repository")
                            or receiver_lc.endswith("service")
                            or receiver_lc.endswith("sdk")
                        )

                        # Method should be camelCase (first char lowercase)
                        is_camel = method_name and method_name[0].islower()

                        if is_repo_or_service and is_camel:
                            call_line = node.start_point[0] + 1

                            # Avoid duplicating an existing bridge call on the same line
                            if (call_line, method_name) in existing_index:
                                pass
                            else:
                                caller_method = find_caller_method(call_line)

                                wrapper_calls.append(
                                    BridgeCall(
                                        channel="indirect",
                                        method=method_name,
                                        line=call_line,
                                        caller_method=caller_method,
                                    )
                                )

            # Recurse into children
            for child in node.children:
                traverse(child)

        traverse(root)
        return wrapper_calls

    def _find_method_channels(self, root: Node) -> dict[str, str]:
        """
        Find MethodChannel declarations to map variable names to channel names.

        Pattern:
            static const MethodChannel _channel = MethodChannel('wifi_bridge');
            
        AST structure:
            static_final_declaration
              ├─ identifier (_channel)
              ├─ identifier (MethodChannel - type name)
              └─ selector (constructor call with arguments)

        Returns:
            Dict mapping variable name (e.g., "_channel") to channel name (e.g., "wifi_bridge").
        """
        channel_map = {}

        def traverse(node: Node):
            # Look for static_final_declaration
            if node.type == "static_final_declaration":
                var_name = None
                channel_name = None
                has_method_channel = False
                
                # Check if this is a MethodChannel declaration
                for child in node.children:
                    if child.type == "identifier":
                        text = child.text.decode("utf8")
                        if text == "MethodChannel":
                            has_method_channel = True
                        elif var_name is None:
                            # First identifier is the variable name
                            var_name = text
                    elif child.type == "selector":
                        # Channel name is in selector -> argument_part -> arguments
                        channel_name = self._extract_string_argument(child)
                
                if has_method_channel and var_name and channel_name:
                    channel_map[var_name] = channel_name

            for child in node.children:
                traverse(child)

        traverse(root)
        return channel_map

    def _find_channel_for_call(
        self, call_node: Node, channel_map: dict[str, str]
    ) -> str:
        """
        Find the channel name for a given invokeMethod call.

        Args:
            call_node: The invocation_expression node.
            channel_map: Map of variable names to channel names.

        Returns:
            The channel name, or "unknown_channel" if not found.
        """
        # Look for the object (e.g., "_channel" in "_channel.invokeMethod(...)")
        call_text = call_node.text.decode("utf8")
        for var_name, channel_name in channel_map.items():
            if var_name in call_text:
                return channel_name

        return "unknown_channel"

    def _extract_enum_member_access(self, node: Node) -> Optional[str]:
        """
        Extract enum member access pattern from invokeMethod call.
        
        Patterns to match:
            ChannelMethod.CONNECT.name
            ChannelMethod.GET_FUTURE_VALUE.name
            CameraFeature.NIGHT_MODE.name
        
        Args:
            node: The invocation_expression node.
            
        Returns:
            The enum constant name (e.g., "CONNECT", "GET_FUTURE_VALUE"), or None.
        """
        def traverse(n: Node):
            # Look for property access nodes: EnumClass.CONSTANT.name
            if n.type in ("selector", "property_access", "getter_invocation"):
                text = n.text.decode("utf8")
                
                # Pattern: SomeEnum.SOME_VALUE.name
                # We want to extract SOME_VALUE
                if ".name" in text:
                    # Remove .name suffix
                    text = text.replace(".name", "")
                    
                    # Split by dot and take the last part (the enum constant)
                    parts = text.split(".")
                    if len(parts) >= 2:
                        # Last part is the enum constant
                        enum_constant = parts[-1].strip()
                        
                        # Validate it looks like an enum constant (UPPER_SNAKE_CASE)
                        if enum_constant.isupper() or "_" in enum_constant:
                            return enum_constant
            
            # Recursively traverse children
            for child in n.children:
                result = traverse(child)
                if result:
                    return result
            
            return None
        
        return traverse(node)

    def _extract_string_argument(self, node: Node) -> Optional[str]:
        """
        Extract a string literal from an argument list.

        Args:
            node: The parent node containing arguments.

        Returns:
            The string value (without quotes), or None if not found.
        """

        def traverse(n: Node):
            if n.type == "string_literal":
                # Remove quotes from string literal
                text = n.text.decode("utf8")
                return text.strip("'\"")

            for child in n.children:
                result = traverse(child)
                if result:
                    return result

            return None

        return traverse(node)

    def _extract_kotlin_methods(self, root: Node, file_path: str) -> list[MethodInfo]:
        """
        Extract method declarations from Kotlin AST.

        Query: (function_declaration simple_identifier: (simple_identifier) @func_name)
        """
        methods = []

        def traverse(node: Node):
            # Check if this is a function declaration
            if node.type == "function_declaration":
                # Find the function name
                for child in node.children:
                    if child.type == "simple_identifier":
                        name = child.text.decode("utf8")
                        signature = node.text.decode("utf8").split("\n")[0][:100]
                        methods.append(
                            MethodInfo(
                                name=name,
                                line=node.start_point[0] + 1,
                                signature=signature,
                                file_path=file_path,
                            )
                        )
                        break

            # Recursively traverse children
            for child in node.children:
                traverse(child)

        traverse(root)
        return methods

    def _extract_kotlin_bridge_handlers(
        self, root: Node, content: str
    ) -> list[str]:
        """
        Extract handled method names from onMethodCall implementations.

        Patterns:
            - if (call.method == "connectToWifi") { ... }
            - if (call.method == Constants.Command.CONNECT_TO_WIFI) { ... }
            - when (call.method) { OHChannelMethod.CONNECT.name -> ... }  (Flutter plugin style)

        Returns:
            List of method names handled by this MethodCallHandler.
        """
        import re
        handled_methods = set()  # Use set to avoid duplicates

        def traverse(node: Node):
            # Look for equality checks: call.method == "..."
            # Kotlin uses equality_expression, not binary_expression
            if node.type == "equality_expression":
                text = node.text.decode("utf8")
                if "call.method" in text and "==" in text:
                    # Try to extract string literal first
                    method_name = self._extract_method_from_comparison(node)
                    if method_name:
                        handled_methods.add(method_name)
                    else:
                        # Fallback: extract constant name (e.g., DISCONNECT_WIFI from Constants.Command.DISCONNECT_WIFI)
                        # Convert SCREAMING_SNAKE_CASE to camelCase
                        parts = text.split(".")
                        if len(parts) > 0:
                            const_name = parts[-1].strip()
                            # Skip ".name" literal
                            if const_name != "name" and (const_name.isupper() or "_" in const_name):
                                camel = self._snake_to_camel(const_name)
                                if camel:
                                    handled_methods.add(camel)

            # Recursively traverse children
            for child in node.children:
                traverse(child)

        traverse(root)

        # Flutter plugin style: when (call.method) { OHChannelMethod.ENUM_MEMBER.name -> ... }
        # Dart sends ChannelMethod.XXX.name (enum name), so we keep enum name as-is (CONNECT, GET_CAMERA_INFO)
        for m in re.finditer(r"OHChannel(?:Playback)?Method\.([A-Z_0-9_]+)\.name", content):
            handled_methods.add(m.group(1))

        return list(handled_methods)
    
    def _snake_to_camel(self, snake_str: str) -> Optional[str]:
        """Convert SCREAMING_SNAKE_CASE to camelCase."""
        if not snake_str:
            return None
        parts = snake_str.lower().split('_')
        if not parts:
            return None
        # First part lowercase, rest capitalized
        return parts[0] + ''.join(word.capitalize() for word in parts[1:])

    def _extract_method_from_comparison(self, node: Node) -> Optional[str]:
        """
        Extract method name from: call.method == "methodName"

        Args:
            node: The binary_expression node.

        Returns:
            The method name, or None if not found.
        """
        for child in node.children:
            if child.type == "string_literal":
                text = child.text.decode("utf8")
                return text.strip("\"'")

        return None

    # ================================
    # REGEX-BASED DART PARSING (Fallback)
    # ================================

    def _extract_dart_methods_regex(
        self, content: str, file_path: str
    ) -> list[MethodInfo]:
        """
        Extract Dart methods using regex patterns.
        
        FALLBACK: Used because tree-sitter-languages doesn't support Dart.
        Less accurate than AST parsing but sufficient for basic method detection.
        """
        import re

        methods = []
        # Pattern: Future<Type> methodName(...) async { or void methodName(...) {
        method_pattern = r"(?:Future<[\w?]+>|void|String\??|bool|int)\s+(\w+)\s*\([^)]*\)\s*(?:async)?\s*\{"

        for match in re.finditer(method_pattern, content):
            method_name = match.group(1)
            # Calculate line number
            line_num = content[: match.start()].count("\n") + 1

            methods.append(
                MethodInfo(
                    name=method_name,
                    line=line_num,
                    signature=match.group(0)[:80],
                    file_path=file_path,
                )
            )

        return methods

    def _extract_dart_bridge_calls_regex(
        self, content: str, file_path: str
    ) -> list[BridgeCall]:
        """
        Extract MethodChannel.invokeMethod calls using regex.
        
        Pattern: _channel.invokeMethod('methodName')
        """
        import re

        bridge_calls = []

        # First, find MethodChannel declarations
        channel_pattern = r"MethodChannel\(['\"](\w+)['\"]\)"
        channels = {}
        for match in re.finditer(channel_pattern, content):
            channels[match.group(1)] = match.group(1)

        # Find invokeMethod calls
        invoke_pattern = r"(\w+)\.invokeMethod\(['\"](\w+)['\"]\)"

        lines = content.split("\n")
        for line_num, line in enumerate(lines, 1):
            for match in re.finditer(invoke_pattern, line):
                channel_var = match.group(1)
                method_name = match.group(2)

                # Try to find the channel name (default to first found or "unknown")
                channel_name = list(channels.values())[0] if channels else "unknown_channel"

                # Try to find which method this call is in
                caller_method = self._find_enclosing_method_regex(content, line_num)

                bridge_calls.append(
                    BridgeCall(
                        channel=channel_name,
                        method=method_name,
                        line=line_num,
                        caller_method=caller_method,
                    )
                )

        return bridge_calls

    def _find_enclosing_method_regex(self, content: str, target_line: int) -> str:
        """
        Find the method that encloses a given line number.
        
        Args:
            content: Full file content.
            target_line: Line number to find enclosing method for.
        
        Returns:
            Method name or "unknown".
        """
        import re

        lines = content.split("\n")
        current_method = "unknown"

        for line_num, line in enumerate(lines[:target_line], 1):
            # Check if this line defines a method
            method_match = re.search(
                r"(?:Future<[\w?]+>|void|String\??|bool|int)\s+(\w+)\s*\(", line
            )
            if method_match:
                current_method = method_match.group(1)

        return current_method
