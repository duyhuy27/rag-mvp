import 'package:flutter/services.dart';

class WifiManager {
  static const MethodChannel _channel = MethodChannel('wifi_bridge');

  Future<bool> connectToWifi(String ssid, String password, bool keepConnect) async {
    try {
      final result = await _channel.invokeMethod('connectToWifi');
      return result as bool;
    } catch (e) {
      print('Failed to connect: $e');
      return false;
    }
  }

  Future<void> disconnectWifi() async {
    await _channel.invokeMethod('disconnectWifi');
  }

  Future<String?> getCurrentSSID() async {
    return await _channel.invokeMethod('getCurrentSSID');
  }
}
