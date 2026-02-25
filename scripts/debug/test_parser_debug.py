#!/usr/bin/env python3
"""Debug script to test Kotlin parser on fixture."""
import sys
from pathlib import Path

# Add app to path
sys.path.insert(0, str(Path(__file__).parent))

from app.services.code_parser import CodeParser

def main():
    parser = CodeParser()
    
    # Read fixture
    kotlin_file = Path("tests/fixtures/bridge_test/WifiHandler.kt")
    content = kotlin_file.read_text()
    
    # Parse
    result = parser.parse_kotlin_file(content, str(kotlin_file))
    
    print("=" * 80)
    print("KOTLIN PARSER TEST RESULTS")
    print("=" * 80)
    print(f"\n📄 File: {kotlin_file}")
    print(f"\n🔧 Methods extracted: {len(result.methods)}")
    for method in result.methods:
        print(f"  - {method.name} (line {method.line})")
        print(f"    Signature: {method.signature[:80]}")
    
    print(f"\n🌉 Bridge handlers extracted: {len(result.bridge_handlers)}")
    for handler in result.bridge_handlers:
        print(f"  - {handler}")
    
    print("\n" + "=" * 80)
    if "onMethodCall" in [m.name for m in result.methods]:
        print("✅ SUCCESS: onMethodCall extracted!")
    else:
        print("❌ FAILURE: onMethodCall NOT extracted!")
    print("=" * 80)

if __name__ == "__main__":
    main()
