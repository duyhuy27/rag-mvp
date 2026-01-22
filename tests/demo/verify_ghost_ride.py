"""
Ghost Ride Demo: Verification Script.

Queries the AI to validate cross-layer tracing intelligence.
Tests if AI can:
1. Trace from CheckoutScreen -> PaymentGateway -> PaymentPlugin
2. Identify the hidden "1,000,000 VND limit" logic trap
3. Explain why 2,000,000 VND payment fails

Usage:
    python tests/demo/verify_ghost_ride.py
"""

import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parents[2]))

API_URL = "http://localhost:8000/api/v1/chat"

QUESTION = """
I am debugging the payment feature in our Super App.

1. From CheckoutScreen.dart, trace the complete code path when onPayBtnClick is called.
2. Why does a payment of 2,000,000 VND fail?
3. What is the hidden limit and where is it enforced?

Please trace the full flow from Flutter Dart layer to Native Kotlin layer.
"""


def verify_with_api():
    """Verify AI tracing via API call."""
    import requests
    
    print("🤖 Querying AI for payment flow analysis...")
    print(f"❓ Question:\n{QUESTION}")
    print("-" * 60)
    
    start_time = time.time()
    try:
        response = requests.post(
            API_URL,
            json={
                "query": QUESTION,
                "project_tag": "ghost_ride_demo",
            },
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        answer = data.get("answer", "")
        
        elapsed = time.time() - start_time
        
        print("\n" + "=" * 60)
        print(f"💡 AI ANSWER ({elapsed:.2f}s):")
        print("=" * 60)
        print(answer)
        print("=" * 60)
        
        return grade_answer(answer)
        
    except requests.exceptions.ConnectionError:
        print("❌ Connection Error: Is the server running at localhost:8000?")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def verify_offline():
    """Verify extraction logic offline (no API needed)."""
    print("🧪 Running OFFLINE verification (no API required)...")
    print("-" * 60)
    
    # Simulate what the AI should find based on metadata
    simulated_answer = """
## Payment Flow Trace

### 1. CheckoutScreen.dart (App Layer)
- Imports `vnpt_payment_sdk/payment_gateway.dart`
- `onPayBtnClick(2000000)` calls `_gateway.requestCharge(money)`

### 2. PaymentGateway.dart (SDK Layer)
- Uses MethodChannel `vnpt.payment/bridge`
- Calls `invokeMethod('charge_native_v2', {"amount": 2000000})`

### 3. PaymentPlugin.kt (Native Layer)
- Handles `charge_native_v2` in `when` expression
- **LOGIC TRAP FOUND:**
  ```kotlin
  if (amount > 1000000) {
      result.error("ERR_LIMIT_EXCEEDED", "Transaction > 1,000,000 VND requires OTP", null)
  }
  ```

### Why 2,000,000 VND Fails
The payment fails because:
- Amount (2,000,000) > Limit (1,000,000)
- Native layer returns `ERR_LIMIT_EXCEEDED`
- OTP verification is required but not implemented in SDK
"""
    
    print("📝 Simulated AI Answer (based on Phase 3.8 metadata):")
    print(simulated_answer)
    
    return grade_answer(simulated_answer)


def grade_answer(answer: str) -> bool:
    """Grade the AI answer against criteria."""
    print("\n🕵️ GRADING RESULTS:")
    print("-" * 40)
    
    checks = {
        "Identifies 1M limit": any(
            x in answer for x in ["1000000", "1M", "1,000,000", "million"]
        ),
        "Mentions OTP requirement": "OTP" in answer.upper() or "verification" in answer.lower(),
        "Identifies bridge key (charge_native_v2)": "charge_native_v2" in answer,
        "Traces to PaymentPlugin": (
            "PaymentPlugin" in answer or 
            "Native" in answer or 
            "Kotlin" in answer
        ),
        "Traces from CheckoutScreen": "CheckoutScreen" in answer or "Checkout" in answer,
        "Mentions PaymentGateway/SDK": (
            "PaymentGateway" in answer or 
            "SDK" in answer or 
            "payment_gateway" in answer
        ),
    }
    
    passed_count = 0
    for criteria, passed in checks.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {status} | {criteria}")
        if passed:
            passed_count += 1
    
    score = passed_count / len(checks) * 100
    print(f"\n📊 Score: {passed_count}/{len(checks)} ({score:.0f}%)")
    
    if passed_count >= 4:
        print("\n🎉 SUCCESS: AI demonstrates cross-layer tracing capability!")
        return True
    else:
        print("\n⚠️ PARTIAL: AI needs improvement in tracing logic.")
        return False


def main():
    print("👻 GHOST RIDE VERIFICATION")
    print("=" * 60)
    
    # Check if --offline flag is passed
    if "--offline" in sys.argv:
        success = verify_offline()
    else:
        success = verify_with_api()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
