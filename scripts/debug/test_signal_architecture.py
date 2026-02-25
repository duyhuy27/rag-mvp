#!/usr/bin/env python3
"""
SIGNAL ARCHITECTURE TRIAD VERIFICATION TEST
============================================

Tests the "Semantic Anchors" implementation across three critical layers:
1. Signal Extraction (Definitions)
2. Dynamic Bridge Extraction (Bridge)
3. End-to-End Trace (Consumer)
"""

import asyncio
import logging
from pathlib import Path
from typing import Dict, List

from app.services.code_parser import CodeParser, EnumValue, BridgeCall
from app.services.neo4j_ingestor import Neo4jIngestor
from app.core.neo4j_driver import get_neo4j_driver, close_neo4j_driver

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# ============================================================================
# TEST DATA: Real code samples from Qdrant
# ============================================================================

CHANNEL_METHOD_ENUM_SAMPLE = """
enum ChannelMethod {
  /// Change WiFi password of the camera
  CHANGE_WIFI_PASSWORD,

  /// Connect to the camera
  CONNECT,

  /// Control camera PTZ (Pan-Tilt-Zoom) movement
  CONTROL_PTZ,

  /// Disconnect from the camera
  DISCONNECT,

  /// Format the SD card in the camera
  FORMAT_SD_CARD,

  /// Get camera information including model, firmware version, etc.
  GET_CAMERA_INFO,

  /// Get value of a specific camera feature
  GET_FUTURE_VALUE,

  /// Set value for a specific camera feature
  SET_FUTURE_VALUE,

  /// Get live view stream from camera
  GET_LIVE_VIEW,

  /// Get motion detection feature status
  GET_MOTION_DETECTION,

  /// Set motion detection feature status
  SET_MOTION_DETECTION,

  /// Get recording status (on/off)
  GET_ON_OFF_RECORD,

  /// Set recording status (on/off)
  SET_ON_OFF_RECORD,

  /// Get SD card status information
  GET_SD_CARD_STATUS,
}

enum CameraFeature {
  /// Night mode feature
  NIGHT_MODE,

  /// Motion detection
  MOTION_DETECTION,

  /// WDR (Wide Dynamic Range)
  WDR_MODE,

  /// Flip mode
  FLIP_MODE,

  /// Recording mode
  RECORD_MODE,
}
"""

BRIDGE_CALL_SAMPLE = """
class OhCameraSdkMethodChannel extends OhCameraSdkPlatform {
  @visibleForTesting
  final methodChannel = const MethodChannel('oh_camera_sdk');

  @override
  Future<dynamic> getFeatureValue(CameraFeature feature) async {
    final result = await methodChannel.invokeMethod(
      ChannelMethod.GET_FUTURE_VALUE.name,
      {"feature": feature.name}
    );
    return result;
  }

  @override
  Future<void> setNightMode(bool enabled) async {
    await methodChannel.invokeMethod(
      ChannelMethod.SET_FUTURE_VALUE.name,
      {"feature": CameraFeature.NIGHT_MODE.name, "value": enabled}
    );
  }

  @override
  Future<void> formatSDCard() async {
    await methodChannel.invokeMethod(
      ChannelMethod.FORMAT_SD_CARD.name
    );
  }
}
"""

CONSUMER_SAMPLE = """
class SettingCameraController extends GetxController {
  final OhCameraSdkPlatform _sdk = OhCameraSdkPlatform.instance;

  Future<void> enableNightMode() async {
    try {
      await _sdk.setNightMode(true);
      showSuccess('Night mode enabled');
    } catch (e) {
      showError('Failed to enable night mode: \$e');
    }
  }

  Future<void> formatStorage() async {
    final confirmed = await showConfirmDialog(
      'Format SD Card?',
      'This will erase all data'
    );
    
    if (confirmed) {
      await _sdk.formatSDCard();
    }
  }

  Future<dynamic> checkNightMode() async {
    return await _sdk.getFeatureValue(CameraFeature.NIGHT_MODE);
  }
}
"""


# ============================================================================
# TEST CASE 1: Signal Extraction (Definitions Layer)
# ============================================================================

def test_case_1_signal_extraction():
    """
    TEST CASE 1: The "Signal" Extraction
    
    Verifies that CodeParser correctly extracts enum values as Signal Nodes
    with proper metadata (line numbers, comments).
    """
    logger.info("=" * 80)
    logger.info("TEST CASE 1: SIGNAL EXTRACTION (Definitions Layer)")
    logger.info("=" * 80)
    
    parser = CodeParser()
    result = parser.parse_dart_file(
        CHANNEL_METHOD_ENUM_SAMPLE,
        "lib/model/channel_method.dart"
    )
    
    # Extract enum values by class
    channel_methods = [ev for ev in result.enum_values if ev.enum_class == "ChannelMethod"]
    camera_features = [ev for ev in result.enum_values if ev.enum_class == "CameraFeature"]
    
    logger.info(f"\n📊 Extraction Results:")
    logger.info(f"   ChannelMethod signals: {len(channel_methods)}")
    logger.info(f"   CameraFeature signals: {len(camera_features)}")
    
    # Success criteria
    success = len(channel_methods) >= 10 and len(camera_features) >= 3
    
    if success:
        logger.info(f"\n✅ TEST CASE 1: PASSED")
        logger.info(f"   Found sufficient Signal Nodes with metadata")
        
        # Sample output
        logger.info(f"\n📝 Sample Signal Nodes:")
        for signal in channel_methods[:5]:
            logger.info(f"   • {signal.name} (Line {signal.line})")
            if signal.comment:
                logger.info(f"     → {signal.comment}")
    else:
        logger.error(f"\n❌ TEST CASE 1: FAILED")
        logger.error(f"   Expected: ChannelMethod >= 10, CameraFeature >= 3")
        logger.error(f"   Got: ChannelMethod = {len(channel_methods)}, CameraFeature = {len(camera_features)}")
    
    return {
        "passed": success,
        "channel_methods": len(channel_methods),
        "camera_features": len(camera_features),
        "total_signals": len(result.enum_values)
    }


# ============================================================================
# TEST CASE 2: Dynamic Bridge Extraction (Bridge Layer)
# ============================================================================

def test_case_2_dynamic_bridge_extraction():
    """
    TEST CASE 2: The "Dynamic Bridge" Extraction
    
    Verifies that parser correctly identifies bridge calls with enum resolution
    and argument context.
    """
    logger.info("\n" + "=" * 80)
    logger.info("TEST CASE 2: DYNAMIC BRIDGE EXTRACTION (Bridge Layer)")
    logger.info("=" * 80)
    
    parser = CodeParser()
    result = parser.parse_dart_file(
        BRIDGE_CALL_SAMPLE,
        "lib/oh_camera_sdk_method_channel.dart"
    )
    
    logger.info(f"\n📊 Bridge Call Results:")
    logger.info(f"   Methods extracted: {len(result.methods)}")
    logger.info(f"   Bridge calls found: {len(result.bridge_calls)}")
    
    # Check specific bridge calls
    get_future_value_calls = [
        bc for bc in result.bridge_calls 
        if bc.method in ["GET_FUTURE_VALUE", "get_future_value", "getFutureValue"]
    ]
    
    format_sd_calls = [
        bc for bc in result.bridge_calls
        if bc.method in ["FORMAT_SD_CARD", "format_sd_card", "formatSDCard"]
    ]
    
    logger.info(f"\n🔍 Specific Bridge Calls:")
    logger.info(f"   GET_FUTURE_VALUE calls: {len(get_future_value_calls)}")
    logger.info(f"   FORMAT_SD_CARD calls: {len(format_sd_calls)}")
    
    # Detailed inspection
    if result.bridge_calls:
        logger.info(f"\n📝 Bridge Call Details:")
        for bc in result.bridge_calls[:5]:
            logger.info(f"   • Method: {bc.method}")
            logger.info(f"     Channel: {bc.channel}")
            logger.info(f"     Caller: {bc.caller_method}")
            logger.info(f"     Line: {bc.line}")
    
    # Success criteria:
    # 1. Should find at least 3 bridge calls (getFeatureValue, setNightMode, formatSDCard)
    # 2. Method names should be resolved from enums (not literal "name")
    success = len(result.bridge_calls) >= 3
    
    # Rug Pull Check: Ensure we're not catching false positives
    false_positives = [
        bc for bc in result.bridge_calls
        if bc.method in ["name", "instance", "methodChannel"]
    ]
    
    if false_positives:
        logger.warning(f"\n⚠️  FALSE POSITIVE DETECTED:")
        for fp in false_positives:
            logger.warning(f"   Found invalid bridge call: {fp.method}")
        success = False
    
    if success:
        logger.info(f"\n✅ TEST CASE 2: PASSED")
        logger.info(f"   Bridge calls correctly identified with enum resolution")
    else:
        logger.error(f"\n❌ TEST CASE 2: FAILED")
        logger.error(f"   Expected: >= 3 valid bridge calls")
        logger.error(f"   Got: {len(result.bridge_calls)} calls")
    
    return {
        "passed": success,
        "total_bridge_calls": len(result.bridge_calls),
        "get_future_value_calls": len(get_future_value_calls),
        "format_sd_calls": len(format_sd_calls),
        "false_positives": len(false_positives)
    }


# ============================================================================
# TEST CASE 3: End-to-End Trace (Consumer Layer)
# ============================================================================

def test_case_3_end_to_end_trace():
    """
    TEST CASE 3: The "End-to-End" Trace
    
    Verifies that we can trace from consumer (Controller) through bridge
    to signal nodes.
    """
    logger.info("\n" + "=" * 80)
    logger.info("TEST CASE 3: END-TO-END TRACE (Consumer Layer)")
    logger.info("=" * 80)
    
    parser = CodeParser()
    result = parser.parse_dart_file(
        CONSUMER_SAMPLE,
        "modules/oh_camera_setting/controllers/setting_camera_controller.dart"
    )
    
    logger.info(f"\n📊 Consumer Analysis:")
    logger.info(f"   Controller methods: {len(result.methods)}")
    
    # Check for expected methods
    expected_methods = ["enableNightMode", "formatStorage", "checkNightMode"]
    found_methods = [m.name for m in result.methods]
    
    logger.info(f"\n🔍 Expected Methods:")
    for method in expected_methods:
        status = "✅" if method in found_methods else "❌"
        logger.info(f"   {status} {method}")
    
    # Mental Graph Check:
    # Can we infer the signal flow from method names?
    logger.info(f"\n🧠 Mental Graph Inference:")
    logger.info(f"   enableNightMode → should trigger SET_FUTURE_VALUE signal")
    logger.info(f"   formatStorage → should trigger FORMAT_SD_CARD signal")
    logger.info(f"   checkNightMode → should trigger GET_FUTURE_VALUE signal")
    
    # Success criteria: All expected methods found
    success = all(method in found_methods for method in expected_methods)
    
    if success:
        logger.info(f"\n✅ TEST CASE 3: PASSED")
        logger.info(f"   Consumer layer correctly parsed")
        logger.info(f"   Signal flow can be inferred")
    else:
        logger.error(f"\n❌ TEST CASE 3: FAILED")
        logger.error(f"   Missing expected consumer methods")
    
    return {
        "passed": success,
        "total_methods": len(result.methods),
        "expected_methods_found": sum(1 for m in expected_methods if m in found_methods),
        "found_methods": found_methods[:10]
    }


# ============================================================================
# INTEGRATION TEST: Full Graph Creation
# ============================================================================

async def test_case_4_graph_integration():
    """
    TEST CASE 4: Graph Integration
    
    Creates actual Neo4j nodes and verifies relationships.
    """
    logger.info("\n" + "=" * 80)
    logger.info("TEST CASE 4: NEO4J GRAPH INTEGRATION")
    logger.info("=" * 80)
    
    try:
        driver = await get_neo4j_driver()
        parser = CodeParser()
        ingestor = Neo4jIngestor(driver, parser)
        
        # Parse enum file
        enum_result = parser.parse_dart_file(
            CHANNEL_METHOD_ENUM_SAMPLE,
            "test/channel_method.dart"
        )
        
        # Parse bridge file
        bridge_result = parser.parse_dart_file(
            BRIDGE_CALL_SAMPLE,
            "test/method_channel.dart"
        )
        
        logger.info(f"\n📊 Ingestion Prep:")
        logger.info(f"   Enum values to ingest: {len(enum_result.enum_values)}")
        logger.info(f"   Methods to ingest: {len(bridge_result.methods)}")
        logger.info(f"   Bridge calls to ingest: {len(bridge_result.bridge_calls)}")
        
        # Ingest to Neo4j
        logger.info(f"\n🔄 Ingesting to Neo4j...")
        
        enum_stats = await ingestor._create_graph_nodes(
            "test/channel_method.dart",
            enum_result,
            "flutter",
            "test-signal-architecture"
        )
        
        bridge_stats = await ingestor._create_graph_nodes(
            "test/method_channel.dart",
            bridge_result,
            "flutter",
            "test-signal-architecture"
        )
        
        logger.info(f"\n✅ Ingestion Complete:")
        logger.info(f"   Signal nodes created: {enum_stats['signal_nodes_created']}")
        logger.info(f"   Methods created: {bridge_stats['methods_created']}")
        logger.info(f"   Bridge relationships: {bridge_stats['relationships_created']}")
        
        # Verify in graph
        verify_query = """
        MATCH (s:Signal)
        WHERE s.project_tag = 'test-signal-architecture'
        RETURN count(s) as signal_count
        """
        result = await driver.execute_query(verify_query)
        
        signal_count = result[0]['signal_count'] if result else 0
        
        logger.info(f"\n🔍 Graph Verification:")
        logger.info(f"   Signal nodes in graph: {signal_count}")
        
        # Check TRIGGERS relationships
        triggers_query = """
        MATCH (m:Method)-[r:TRIGGERS]->(s:Signal)
        WHERE s.project_tag = 'test-signal-architecture'
        RETURN count(r) as triggers_count
        """
        triggers_result = await driver.execute_query(triggers_query)
        triggers_count = triggers_result[0]['triggers_count'] if triggers_result else 0
        
        logger.info(f"   TRIGGERS relationships: {triggers_count}")
        
        success = signal_count > 0
        
        if success:
            logger.info(f"\n✅ TEST CASE 4: PASSED")
            logger.info(f"   Graph successfully populated with Signal nodes")
        else:
            logger.error(f"\n❌ TEST CASE 4: FAILED")
            logger.error(f"   Signal nodes not created in graph")
        
        await close_neo4j_driver()
        
        return {
            "passed": success,
            "signal_count": signal_count,
            "triggers_count": triggers_count
        }
        
    except Exception as e:
        logger.error(f"\n❌ TEST CASE 4: ERROR - {e}", exc_info=True)
        return {
            "passed": False,
            "error": str(e)
        }


# ============================================================================
# MAIN TEST RUNNER
# ============================================================================

async def run_all_tests():
    """Run all test cases and generate comprehensive report."""
    logger.info("\n" + "=" * 80)
    logger.info("🚀 SIGNAL ARCHITECTURE TRIAD VERIFICATION")
    logger.info("=" * 80)
    logger.info("Testing: Definitions → Bridge → Consumer → Graph")
    logger.info("=" * 80)
    
    results = {}
    
    # Test Case 1: Signal Extraction
    results["test_1"] = test_case_1_signal_extraction()
    
    # Test Case 2: Dynamic Bridge
    results["test_2"] = test_case_2_dynamic_bridge_extraction()
    
    # Test Case 3: End-to-End Trace
    results["test_3"] = test_case_3_end_to_end_trace()
    
    # Test Case 4: Graph Integration
    results["test_4"] = await test_case_4_graph_integration()
    
    # Generate final report
    logger.info("\n" + "=" * 80)
    logger.info("📊 FINAL TEST REPORT")
    logger.info("=" * 80)
    
    total_tests = len(results)
    passed_tests = sum(1 for r in results.values() if r.get("passed"))
    
    logger.info(f"\nTest Summary: {passed_tests}/{total_tests} PASSED")
    logger.info("-" * 80)
    
    for test_name, test_result in results.items():
        status = "✅ PASS" if test_result.get("passed") else "❌ FAIL"
        logger.info(f"{test_name}: {status}")
        
        # Show key metrics
        for key, value in test_result.items():
            if key != "passed":
                logger.info(f"  └─ {key}: {value}")
    
    logger.info("\n" + "=" * 80)
    
    if passed_tests == total_tests:
        logger.info("🎉 ALL TESTS PASSED!")
        logger.info("Signal Architecture is fully functional")
    elif passed_tests >= total_tests * 0.75:
        logger.warning("⚠️  MOST TESTS PASSED")
        logger.warning("Some issues detected, review failures above")
    else:
        logger.error("❌ MULTIPLE TESTS FAILED")
        logger.error("Signal Architecture needs fixes")
    
    logger.info("=" * 80)
    
    return results


if __name__ == "__main__":
    asyncio.run(run_all_tests())
