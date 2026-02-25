package com.example.native

import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel

object Constants {
    object Command {
        const val CONNECT_TO_WIFI = "connectToWifi"
        const val DISCONNECT_WIFI = "disconnectWifi"
        const val GET_CURRENT_SSID = "getCurrentSSID"
    }
}

class WifiHandler : MethodChannel.MethodCallHandler {
    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        if (call.method == "connectToWifi") {
            val ssid = call.argument<String>("ssid")
            val password = call.argument<String>("password")
            val keepConnect = call.argument<Boolean>("keepConnect") ?: false

            // Handle connection logic
            result.success(true)
        } else if (call.method == Constants.Command.DISCONNECT_WIFI) {
            // Handle disconnect
            result.success(null)
        } else if (call.method == Constants.Command.GET_CURRENT_SSID) {
            // Get SSID
            result.success("TestSSID")
        } else {
            result.notImplemented()
        }
    }
}
