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