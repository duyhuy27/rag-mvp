"""
Ghost Ride Demo: Setup Script.

Creates a mock Super App workspace with 3-layer architecture:
1. App Layer (checkout_screen.dart) - Imports SDK
2. SDK Layer (payment_gateway.dart) - Calls Native via MethodChannel
3. Native Layer (PaymentPlugin.kt) - Hidden logic trap (> 1M requires OTP)

Usage:
    python tests/demo/setup_ghost_ride.py
"""

import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parents[2]))

# Configuration
DEMO_ROOT = Path(__file__).parent / "ghost_ride_workspace"

FILES = {
    # 1. APP LAYER: checkout_screen.dart (Calls SDK via Import)
    "super_app/lib/features/payment/checkout_screen.dart": """
import 'package:flutter/material.dart';
import 'package:vnpt_payment_sdk/payment_gateway.dart';

class CheckoutScreen extends StatefulWidget {
  @override
  _CheckoutScreenState createState() => _CheckoutScreenState();
}

class _CheckoutScreenState extends State<CheckoutScreen> {
  final _gateway = PaymentGateway();

  void onPayBtnClick(int money) {
    print("User requesting payment: $money VND");
    // Call SDK to process payment
    _gateway.requestCharge(money);
  }
  
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: ElevatedButton(
        child: Text("Pay Now"),
        onPressed: () => onPayBtnClick(2000000), // 2M VND - will fail!
      ),
    );
  }
}
""",
    # 2. SDK LAYER: payment_gateway.dart (Calls Native via Bridge)
    "vnpt_payment_sdk/lib/payment_gateway.dart": """
import 'package:flutter/services.dart';

class PaymentGateway {
  static const platform = MethodChannel('vnpt.payment/bridge');

  Future<void> requestCharge(int amount) async {
    try {
      // Bridge call to native layer
      final String result = await platform.invokeMethod('charge_native_v2', {
        "amount": amount,
        "currency": "VND"
      });
      print("Payment Result: $result");
    } catch (e) {
      print("Bridge Error: $e");
      rethrow;
    }
  }
  
  Future<int> getBalance() async {
    final balance = await platform.invokeMethod('get_balance');
    return balance as int;
  }
}
""",
    # 3. NATIVE LAYER: PaymentPlugin.kt (Hidden Logic Trap)
    "android_core/src/main/kotlin/com/vnpt/core/PaymentPlugin.kt": """
package com.vnpt.core

import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel

class PaymentPlugin : MethodChannel.MethodCallHandler {
    
    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "charge_native_v2" -> {
                val amount = call.argument<Int>("amount") ?: 0
                
                // ===== HIDDEN LOGIC TRAP =====
                // Transactions over 1,000,000 VND require OTP verification
                // This is NOT documented in SDK layer!
                if (amount > 1000000) {
                    result.error(
                        "ERR_LIMIT_EXCEEDED", 
                        "Transaction amount > 1,000,000 VND requires OTP verification", 
                        null
                    )
                } else {
                    processPayment(amount)
                    result.success("TX_SUCCESS_${amount}")
                }
            }
            "get_balance" -> {
                result.success(5000000)
            }
            else -> result.notImplemented()
        }
    }
    
    private fun processPayment(amount: Int) {
        // Actual payment processing logic
        println("Processing payment: $amount VND")
    }
}
""",
}


def create_workspace():
    """Create the Ghost Ride workspace with all mock files."""
    print(f"👻 Creating Ghost Ride Workspace at '{DEMO_ROOT}'...")
    
    for relative_path, content in FILES.items():
        file_path = DEMO_ROOT / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content.strip())
        
        print(f"  ✓ Created: {relative_path}")
    
    print(f"\n✅ Workspace created with {len(FILES)} files.")
    return True


def test_extraction_locally():
    """Test that Phase 3.8 extraction works on created files."""
    print("\n🧪 Testing Phase 3.8 extraction locally...")
    
    # Import extraction function (mirrors git_ingestor.py)
    import re
    
    # Regex patterns (mirrored from git_ingestor.py)
    _RE_DART_BRIDGE = re.compile(r'\.invokeMethod\s*\(\s*[\'"]([^\'"]+)[\'"]')
    _RE_DART_IMPORT = re.compile(r'^\s*import\s+[\'"]package:([^/]+)/', re.MULTILINE)
    _RE_DART_CLASS = re.compile(r'\bclass\s+(\w+)')
    _RE_KT_BRIDGE = re.compile(
        r'call\.method\s*==\s*[\'"]([^\'"]+)[\'"]|'
        r'case\s*[\'"]([^\'"]+)[\'"]|'
        r'[\'"]([^\'"]+)[\'"]\s*->'
    )
    
    results = {}
    
    for relative_path, content in FILES.items():
        ext = Path(relative_path).suffix.lower()
        
        if ext == ".dart":
            bridge_keys = _RE_DART_BRIDGE.findall(content)
            imports = _RE_DART_IMPORT.findall(content)
            classes = _RE_DART_CLASS.findall(content)
            results[relative_path] = {
                "bridge_keys": bridge_keys,
                "imports": imports,
                "definitions": classes,
            }
        elif ext == ".kt":
            matches = _RE_KT_BRIDGE.findall(content)
            bridge_keys = [m for tup in matches for m in tup if m]
            results[relative_path] = {
                "bridge_keys": bridge_keys,
                "definitions": _RE_DART_CLASS.findall(content),
            }
    
    print("\n📊 Extraction Results:")
    print("-" * 60)
    
    for path, data in results.items():
        print(f"\n📁 {path}")
        for key, values in data.items():
            if values:
                print(f"   {key}: {values}")
    
    # Verify cross-layer tracing
    print("\n" + "=" * 60)
    print("🔗 CROSS-LAYER TRACING VERIFICATION")
    print("=" * 60)
    
    # 1. App -> SDK (via import)
    app_imports = results.get(
        "super_app/lib/features/payment/checkout_screen.dart", {}
    ).get("imports", [])
    
    if "vnpt_payment_sdk" in app_imports:
        print("✅ App -> SDK: vnpt_payment_sdk imported")
    else:
        print("❌ App -> SDK: Import not detected")
    
    # 2. SDK -> Native (via bridge_key)
    sdk_bridges = results.get(
        "vnpt_payment_sdk/lib/payment_gateway.dart", {}
    ).get("bridge_keys", [])
    
    if "charge_native_v2" in sdk_bridges:
        print("✅ SDK -> Native: charge_native_v2 bridge detected")
    else:
        print("❌ SDK -> Native: Bridge not detected")
    
    # 3. Native handles bridge
    native_bridges = results.get(
        "android_core/src/main/kotlin/com/vnpt/core/PaymentPlugin.kt", {}
    ).get("bridge_keys", [])
    
    if "charge_native_v2" in native_bridges:
        print("✅ Native Handler: charge_native_v2 handler detected")
    else:
        print("❌ Native Handler: Handler not detected")
    
    print("\n🎯 Logic Trap Location:")
    print("   File: PaymentPlugin.kt")
    print("   Condition: amount > 1,000,000 VND")
    print("   Error: ERR_LIMIT_EXCEEDED (OTP required)")
    
    return True


if __name__ == "__main__":
    create_workspace()
    test_extraction_locally()
    print("\n👻 Ghost Ride setup complete!")
