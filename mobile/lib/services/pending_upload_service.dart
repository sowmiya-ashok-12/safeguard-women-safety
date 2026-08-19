import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import '../core/constants.dart';

class PendingUploadService {
  static Future<List<Map<String, dynamic>>> getPendingUploads() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final String? jsonStr = prefs.getString(AppConstants.pendingUploadsKey);
      if (jsonStr == null || jsonStr.isEmpty) {
        return [];
      }
      final decoded = jsonDecode(jsonStr);
      if (decoded is List) {
        return decoded.map((item) => Map<String, dynamic>.from(item as Map)).toList();
      }
      return [];
    } catch (_) {
      return [];
    }
  }

  static Future<void> savePendingUpload(String eventId, String filePath) async {
    final uploads = await getPendingUploads();
    
    // Deduplicate by event_id
    final index = uploads.indexWhere((u) => u['event_id'] == eventId);
    final record = {
      'event_id': eventId,
      'file_path': filePath,
      'created_at': DateTime.now().toIso8601String(),
    };

    if (index >= 0) {
      uploads[index] = record;
    } else {
      uploads.add(record);
    }

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(AppConstants.pendingUploadsKey, jsonEncode(uploads));
  }

  static Future<void> removePendingUpload(String eventId) async {
    final uploads = await getPendingUploads();
    uploads.removeWhere((u) => u['event_id'] == eventId);

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(AppConstants.pendingUploadsKey, jsonEncode(uploads));
  }

  static Future<void> clearPendingUploads() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(AppConstants.pendingUploadsKey);
  }
}
