#!/usr/bin/env python3
"""Test enum extraction from fixture."""

import asyncio
import logging
from pathlib import Path

from app.services.code_parser import CodeParser

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Sample Dart enum code (simplified from ChannelMethod.dart)
SAMPLE_DART_ENUM = """
enum ChannelMethod {
  /// Change WiFi password of the camera
  CHANGE_WIFI_PASSWORD,

  /// Connect to the camera
  CONNECT,

  /// Control camera PTZ (Pan-Tilt-Zoom) movement
  CONTROL_PTZ,

  /// Disconnect from the camera
  DISCONNECT,
  
  /// Get live view stream from camera
  GET_LIVE_VIEW,
}

enum CameraFeature {
  /// Night mode feature
  NIGHT_MODE,
  
  /// Motion detection
  MOTION_DETECTION,
}
"""

def main():
    parser = CodeParser()
    
    result = parser.parse_dart_file(SAMPLE_DART_ENUM, "test_enum.dart")
    
    print("=" * 80)
    print("ENUM EXTRACTION TEST RESULTS")
    print("=" * 80)
    
    print(f"\n📊 Statistics:")
    print(f"  Methods extracted: {len(result.methods)}")
    print(f"  Bridge calls extracted: {len(result.bridge_calls)}")
    print(f"  Enum values extracted: {len(result.enum_values)}")
    
    if result.enum_values:
        print(f"\n✅ SUCCESS! Extracted {len(result.enum_values)} Signal Nodes:")
        for enum_val in result.enum_values:
            print(f"\n  Signal: {enum_val.name}")
            print(f"    Class: {enum_val.enum_class}")
            print(f"    Line: {enum_val.line}")
            if enum_val.comment:
                print(f"    Comment: {enum_val.comment}")
    else:
        print("\n❌ FAILURE: No enum values extracted!")
    
    print("\n" + "=" * 80)

if __name__ == "__main__":
    main()
