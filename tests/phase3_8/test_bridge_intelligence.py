"""
Phase 3.8: Bridge Intelligence Integration Tests.

Scenario: "Super Camera Feature" tracing across 3 layers:
1. App Layer (Dart) → imports vnpt_camera_sdk
2. SDK Layer (Dart) → defines CameraManager, invokeMethod('native_start_cam')
3. Native Layer (Kotlin) → handles 'native_start_cam'

Test verifies cross-layer tracing via structured metadata.
"""

import pytest
import re
import sys
from pathlib import Path
from typing import Dict, List

# Add project root to path
sys.path.insert(0, str(Path(__file__).parents[2]))


# ==================================
# Re-define regex patterns here (mirror git_ingestor.py)
# This avoids importing full module with FastAPI dependencies
# ==================================

# Dart patterns
_RE_DART_BRIDGE = re.compile(r'\.invokeMethod\s*\(\s*[\'"]([^\'"]+)[\'"]')
_RE_DART_IMPORT = re.compile(r'^\s*import\s+[\'"]package:([^/]+)/', re.MULTILINE)
_RE_DART_CLASS = re.compile(r'\bclass\s+(\w+)')

# Kotlin/Java patterns
_RE_KT_BRIDGE = re.compile(
    r'call\.method\s*==\s*[\'"]([^\'"]+)[\'"]|'
    r'case\s*[\'"]([^\'"]+)[\'"]|'
    r'[\'"]([^\'"]+)[\'"]\s*->'
)
_RE_KT_CLASS = re.compile(r'\bclass\s+(\w+)')
_RE_KT_FUNC = re.compile(r'\bfun\s+(\w+)\s*\(')

# Swift patterns
_RE_SWIFT_BRIDGE = re.compile(r'call\.method\s*==\s*[\'"]([^\'"]+)[\'"]')
_RE_SWIFT_CLASS = re.compile(r'\bclass\s+(\w+)')
_RE_SWIFT_FUNC = re.compile(r'\bfunc\s+(\w+)\s*\(')

# System imports filter
_SYSTEM_IMPORTS = frozenset({
    "dart", "flutter", "async", "collection", "convert", "io", "math",
    "typed_data", "meta", "path", "http",
    "java", "kotlin", "android", "androidx", "com.google",
    "swift", "foundation", "uikit", "swiftui", "combine", "coregraphics",
})


def extract_code_structure(content: str, extension: str) -> Dict[str, List[str]]:
    """
    Standalone extraction function (mirrors GitIngestor._extract_code_structure).
    Used for testing without instantiating full GitIngestor with dependencies.
    """
    result: Dict[str, List[str]] = {
        "bridge_keys": [],
        "imports": [],
        "definitions": [],
    }
    
    ext = extension.lower()
    
    if ext == ".dart":
        result["bridge_keys"] = _RE_DART_BRIDGE.findall(content)
        raw_imports = _RE_DART_IMPORT.findall(content)
        result["imports"] = [
            pkg for pkg in raw_imports
            if pkg.lower() not in _SYSTEM_IMPORTS
        ]
        result["definitions"] = _RE_DART_CLASS.findall(content)
    
    elif ext in (".kt", ".java"):
        matches = _RE_KT_BRIDGE.findall(content)
        result["bridge_keys"] = [m for tup in matches for m in tup if m]
        classes = _RE_KT_CLASS.findall(content)
        if ext == ".kt":
            funcs = _RE_KT_FUNC.findall(content)
        else:
            funcs = []  # Simplified for test
        result["definitions"] = classes + funcs
    
    elif ext in (".swift", ".m"):
        result["bridge_keys"] = _RE_SWIFT_BRIDGE.findall(content)
        classes = _RE_SWIFT_CLASS.findall(content)
        funcs = _RE_SWIFT_FUNC.findall(content)
        result["definitions"] = classes + funcs
    
    return result


# ==================================
# Test Fixtures: Super Camera Feature
# ==================================

DART_APP_MAIN = """
import 'package:flutter/material.dart';
import 'package:vnpt_camera_sdk/manager.dart';
import 'package:payment_core/client.dart';

class MyApp extends StatelessWidget {
  void startCamera() {
    CameraManager().open();
  }
}
"""

DART_SDK_MANAGER = """
import 'dart:async';
import 'package:flutter/services.dart';

class CameraManager {
  static const MethodChannel _channel = MethodChannel('vnpt_camera');
  
  Future<void> open() async {
    await _channel.invokeMethod('native_start_cam');
    await _channel.invokeMethod('turn_on_flash');
  }
  
  Future<void> close() async {
    await _channel.invokeMethod('native_stop_cam');
  }
}

class CameraConfig {
  final int quality;
  CameraConfig(this.quality);
}
"""

KOTLIN_PLUGIN = """
package com.vnpt.camera

import io.flutter.plugin.common.MethodChannel

class CameraPlugin : FlutterPlugin, MethodChannel.MethodCallHandler {
    
    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "native_start_cam" -> startCamera(result)
            "native_stop_cam" -> stopCamera(result)
            "turn_on_flash" -> setFlash(true, result)
        }
    }
    
    private fun startCamera(result: MethodChannel.Result) {
        // Start camera implementation
    }
    
    private fun stopCamera(result: MethodChannel.Result) {
        // Stop camera implementation
    }
    
    private fun setFlash(on: Boolean, result: MethodChannel.Result) {
        // Flash control
    }
}
"""

JAVA_PLUGIN = """
package com.vnpt.camera;

import io.flutter.plugin.common.MethodChannel;

public class CameraPlugin implements MethodChannel.MethodCallHandler {
    
    @Override
    public void onMethodCall(MethodCall call, MethodChannel.Result result) {
        switch (call.method) {
            case "native_start_cam":
                startCamera(result);
                break;
            case "native_stop_cam":
                stopCamera(result);
                break;
        }
    }
    
    private void startCamera(MethodChannel.Result result) {
        // Implementation
    }
    
    private void stopCamera(MethodChannel.Result result) {
        // Implementation
    }
}
"""

SWIFT_PLUGIN = """
import Flutter

public class CameraPlugin: NSObject, FlutterPlugin {
    
    public func handle(_ call: FlutterMethodCall, result: @escaping FlutterResult) {
        if call.method == "native_start_cam" {
            startCamera(result: result)
        } else if call.method == "native_stop_cam" {
            stopCamera(result: result)
        }
    }
    
    private func startCamera(result: FlutterResult) {
        // Implementation
    }
    
    private func stopCamera(result: FlutterResult) {
        // Implementation
    }
}
"""


# ==================================
# Unit Tests: Regex Patterns
# ==================================

class TestDartPatterns:
    """Test Dart outgoing bridge detection."""
    
    def test_dart_bridge_invokemethod(self):
        """Verify invokeMethod detection."""
        matches = _RE_DART_BRIDGE.findall(DART_SDK_MANAGER)
        assert "native_start_cam" in matches
        assert "turn_on_flash" in matches
        assert "native_stop_cam" in matches
        assert len(matches) == 3
    
    def test_dart_import_package(self):
        """Verify package import extraction."""
        matches = _RE_DART_IMPORT.findall(DART_APP_MAIN)
        # flutter is system import, should be filtered later
        assert "vnpt_camera_sdk" in matches
        assert "payment_core" in matches
    
    def test_dart_import_filter_system(self):
        """Verify system imports are in blacklist."""
        matches = _RE_DART_IMPORT.findall(DART_SDK_MANAGER)
        # 'flutter' should match but be filtered
        non_system = [m for m in matches if m.lower() not in _SYSTEM_IMPORTS]
        assert len(non_system) == 0  # All are system imports
    
    def test_dart_class_definition(self):
        """Verify class definition extraction."""
        matches = _RE_DART_CLASS.findall(DART_SDK_MANAGER)
        assert "CameraManager" in matches
        assert "CameraConfig" in matches
        assert len(matches) == 2


class TestKotlinPatterns:
    """Test Kotlin/Java incoming bridge detection."""
    
    def test_kotlin_when_expression(self):
        """Verify Kotlin when expression detection."""
        matches = _RE_KT_BRIDGE.findall(KOTLIN_PLUGIN)
        # Flatten tuples and filter empty
        bridge_keys = [m for tup in matches for m in tup if m]
        assert "native_start_cam" in bridge_keys
        assert "native_stop_cam" in bridge_keys
        assert "turn_on_flash" in bridge_keys
    
    def test_java_switch_case(self):
        """Verify Java switch-case detection."""
        matches = _RE_KT_BRIDGE.findall(JAVA_PLUGIN)
        bridge_keys = [m for tup in matches for m in tup if m]
        assert "native_start_cam" in bridge_keys
        assert "native_stop_cam" in bridge_keys
    
    def test_kotlin_class_definition(self):
        """Verify Kotlin class extraction."""
        matches = _RE_KT_CLASS.findall(KOTLIN_PLUGIN)
        assert "CameraPlugin" in matches
    
    def test_kotlin_function_definition(self):
        """Verify Kotlin function extraction."""
        matches = _RE_KT_FUNC.findall(KOTLIN_PLUGIN)
        assert "onMethodCall" in matches
        assert "startCamera" in matches
        assert "stopCamera" in matches
        assert "setFlash" in matches


class TestSwiftPatterns:
    """Test Swift incoming bridge detection."""
    
    def test_swift_bridge_ifelse(self):
        """Verify Swift if-else detection."""
        matches = _RE_SWIFT_BRIDGE.findall(SWIFT_PLUGIN)
        assert "native_start_cam" in matches
        assert "native_stop_cam" in matches
    
    def test_swift_class_definition(self):
        """Verify Swift class extraction."""
        matches = _RE_SWIFT_CLASS.findall(SWIFT_PLUGIN)
        assert "CameraPlugin" in matches
    
    def test_swift_function_definition(self):
        """Verify Swift function extraction."""
        matches = _RE_SWIFT_FUNC.findall(SWIFT_PLUGIN)
        assert "handle" in matches
        assert "startCamera" in matches
        assert "stopCamera" in matches


# ==================================
# Integration Tests: _extract_code_structure
# ==================================

class TestExtractCodeStructure:
    """Test extract_code_structure standalone function."""
    
    def test_dart_full_extraction(self):
        """Verify complete Dart extraction."""
        result = extract_code_structure(DART_SDK_MANAGER, ".dart")
        
        # Bridge keys
        assert "native_start_cam" in result["bridge_keys"]
        assert "turn_on_flash" in result["bridge_keys"]
        assert "native_stop_cam" in result["bridge_keys"]
        
        # Imports (system filtered)
        assert len(result["imports"]) == 0  # All system imports
        
        # Definitions
        assert "CameraManager" in result["definitions"]
        assert "CameraConfig" in result["definitions"]
    
    def test_dart_with_external_imports(self):
        """Verify external imports are extracted."""
        result = extract_code_structure(DART_APP_MAIN, ".dart")
        
        # External packages
        assert "vnpt_camera_sdk" in result["imports"]
        assert "payment_core" in result["imports"]
        
        # flutter should be filtered
        assert "flutter" not in result["imports"]
    
    def test_kotlin_full_extraction(self):
        """Verify complete Kotlin extraction."""
        result = extract_code_structure(KOTLIN_PLUGIN, ".kt")
        
        # Bridge keys (when expression)
        assert "native_start_cam" in result["bridge_keys"]
        assert "native_stop_cam" in result["bridge_keys"]
        assert "turn_on_flash" in result["bridge_keys"]
        
        # Definitions (classes + functions)
        assert "CameraPlugin" in result["definitions"]
        assert "onMethodCall" in result["definitions"]
        assert "startCamera" in result["definitions"]
    
    def test_java_full_extraction(self):
        """Verify Java switch-case extraction."""
        result = extract_code_structure(JAVA_PLUGIN, ".java")
        
        # Bridge keys
        assert "native_start_cam" in result["bridge_keys"]
        assert "native_stop_cam" in result["bridge_keys"]
        
        # Definitions
        assert "CameraPlugin" in result["definitions"]
    
    def test_swift_full_extraction(self):
        """Verify Swift extraction."""
        result = extract_code_structure(SWIFT_PLUGIN, ".swift")
        
        # Bridge keys
        assert "native_start_cam" in result["bridge_keys"]
        assert "native_stop_cam" in result["bridge_keys"]
        
        # Definitions
        assert "CameraPlugin" in result["definitions"]
        assert "handle" in result["definitions"]
    
    def test_unsupported_extension(self):
        """Verify unsupported files return empty results."""
        result = extract_code_structure("print('hello')", ".py")
        
        assert result["bridge_keys"] == []
        assert result["imports"] == []
        assert result["definitions"] == []


# ==================================
# E2E Test: Super Camera Feature Tracing
# ==================================

class TestSuperCameraFeatureTracing:
    """
    E2E scenario: Trace camera feature across 3 layers.
    
    Scenario:
    1. app_main.dart imports vnpt_camera_sdk
    2. manager.dart (SDK) invokes 'native_start_cam'
    3. CameraPlugin.kt handles 'native_start_cam'
    
    Verify that metadata enables cross-layer discovery.
    """
    
    def test_layer_tracing_app_to_sdk(self):
        """
        Given: app_main.dart imports vnpt_camera_sdk
        When: We query for files importing vnpt_camera_sdk
        Then: We can trace to SDK files
        """
        app_result = extract_code_structure(DART_APP_MAIN, ".dart")
        
        # App imports vnpt_camera_sdk
        assert "vnpt_camera_sdk" in app_result["imports"]
        
        # This import can be used to find SDK files
        # (In real scenario: search Qdrant for defined_symbols from vnpt_camera_sdk)
    
    def test_layer_tracing_sdk_to_native(self):
        """
        Given: SDK manager.dart invokes 'native_start_cam'
        When: We search for bridge_key 'native_start_cam'
        Then: We find both SDK and Native files
        """
        sdk_result = extract_code_structure(DART_SDK_MANAGER, ".dart")
        kotlin_result = extract_code_structure(KOTLIN_PLUGIN, ".kt")
        
        # SDK invokes (outgoing)
        assert "native_start_cam" in sdk_result["bridge_keys"]
        
        # Native handles (incoming)
        assert "native_start_cam" in kotlin_result["bridge_keys"]
        
        # CRUCIAL: Same bridge_key enables cross-layer tracing
        common_key = "native_start_cam"
        assert common_key in sdk_result["bridge_keys"]
        assert common_key in kotlin_result["bridge_keys"]
    
    def test_symbol_lookup(self):
        """
        Given: app_main.dart uses CameraManager
        When: We search for defined_symbol 'CameraManager'
        Then: We find manager.dart
        """
        sdk_result = extract_code_structure(DART_SDK_MANAGER, ".dart")
        
        # CameraManager is defined in SDK
        assert "CameraManager" in sdk_result["definitions"]
        
        # This enables symbol-based lookup from app_main.dart


class TestSystemImportFiltering:
    """Verify system imports are properly filtered."""
    
    def test_dart_system_imports_filtered(self):
        """Verify dart:*, flutter:* are filtered."""
        dart_code = """
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:my_custom_sdk/client.dart';
"""
        matches = _RE_DART_IMPORT.findall(dart_code)
        non_system = [m for m in matches if m.lower() not in _SYSTEM_IMPORTS]
        
        assert "my_custom_sdk" in non_system
        assert len(non_system) == 1
    
    def test_system_imports_blacklist_complete(self):
        """Verify all common system imports are in blacklist."""
        # Dart/Flutter
        assert "dart" in _SYSTEM_IMPORTS
        assert "flutter" in _SYSTEM_IMPORTS
        assert "async" in _SYSTEM_IMPORTS
        assert "collection" in _SYSTEM_IMPORTS
        assert "convert" in _SYSTEM_IMPORTS
        
        # Android/Java
        assert "android" in _SYSTEM_IMPORTS
        assert "androidx" in _SYSTEM_IMPORTS
        
        # iOS/Swift
        assert "foundation" in _SYSTEM_IMPORTS
        assert "uikit" in _SYSTEM_IMPORTS


# ==================================
# Entry Point
# ==================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
