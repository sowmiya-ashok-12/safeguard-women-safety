import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

class AppConstants {
  // Build-time configurable API Base URL via: --dart-define=API_BASE_URL=https://your-api.com
  static const String _defaultBuildUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: '',
  );

  static const String _prefsApiUrlKey = 'custom_api_base_url';

  // Default fallback URLs based on platform
  static String get defaultBaseUrl {
    if (_defaultBuildUrl.isNotEmpty) {
      return _defaultBuildUrl;
    }
    // Android emulator default vs web/desktop/iOS default
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  // Active Base URL (Dynamic, user configurable)
  static String _activeBaseUrl = '';

  static Future<String> getBaseUrl() async {
    if (_activeBaseUrl.isNotEmpty) {
      return _activeBaseUrl;
    }
    try {
      final prefs = await SharedPreferences.getInstance();
      final savedUrl = prefs.getString(_prefsApiUrlKey);
      if (savedUrl != null && savedUrl.trim().isNotEmpty) {
        _activeBaseUrl = savedUrl.trim();
        return _activeBaseUrl;
      }
    } catch (_) {}
    _activeBaseUrl = defaultBaseUrl;
    return _activeBaseUrl;
  }

  static Future<void> setBaseUrl(String newUrl) async {
    final sanitized = newUrl.trim().replaceAll(RegExp(r'/+$'), '');
    _activeBaseUrl = sanitized;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefsApiUrlKey, sanitized);
  }

  // Storage Keys
  static const String tokenKey = 'safeguard_jwt_token';
  static const String userKey = 'safeguard_user_info';
  static const String pendingUploadsKey = 'pending_video_uploads';


  // Application Info
  static const String appName = 'SafeGuard';
  static const String appTagline = 'AI-Powered Women Safety & Emergency Response';
  static const String appVersion = '1.0.0';
}
